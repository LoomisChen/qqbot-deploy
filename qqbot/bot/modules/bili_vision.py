"""Bilibili lightweight video reader: metadata + WBI subtitles + top comments + sprite.

Design goals:
- Zero extra third-party dependencies (pure stdlib + caller's aiohttp session).
- Avoid downloading full 360p MP4 files when metadata + subtitles + hot comments
  + storyboard sprite already give the LLM full context at <300 KB.
- Supports:
  1) WBI signing for `/x/player/wbi/v2` subtitles (official & AI subtitles).
  2) Hot comments from `/x/v2/reply/main`.
  3) Official storyboard sprite sheet via `/x/player/videoshot` (no FFmpeg needed),
     optional local FFmpeg 3x3 sprite extraction if `ffmpeg` is available, and
     graceful fallback to the HD cover `pic`.
  4) 30-minute in-memory TTL cache + request throttling + -412/-352 circuit backoff.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import shutil
import time
import urllib.parse
from typing import Any

BILI_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
_API_SPI = "https://api.bilibili.com/x/frontend/finger/spi"
_API_NAV = "https://api.bilibili.com/x/web-interface/nav"
_API_VIEW = "https://api.bilibili.com/x/web-interface/view"
_API_PLAYER_WBI = "https://api.bilibili.com/x/player/wbi/v2"
_API_REPLY_MAIN = "https://api.bilibili.com/x/v2/reply/main"
_API_VIDEOSHOT = "https://api.bilibili.com/x/player/videoshot"

_BVID_RE = re.compile(r"\bBV[0-9A-Za-z]{10}\b")
_B23_RE = re.compile(r"https?://(?:b23\.tv|bili2233\.cn)/[0-9A-Za-z_-]+")
_BAN_CODES = frozenset({-412, -352, -799, -509, -10403})

_MIXIN_KEY_ENC_TAB = (
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
)

_WBI_CACHE: dict[str, Any] = {"key": "", "expires": 0.0}
_SPI_COOKIE_CACHE: dict[str, Any] = {"cookie": "", "expires": 0.0}
_DIGEST_CACHE: dict[tuple[str, int], tuple[float, dict[str, Any]]] = {}
_CIRCUIT_UNTIL: float = 0.0
_LAST_REQ_AT: float = 0.0
_DIGEST_TTL_S = 1800.0
_WBI_TTL_S = 600.0
_THROTTLE_GAP_S = 0.30


def bili_headers(cookie: str = "", referer: str = "https://www.bilibili.com/") -> dict[str, str]:
    headers = {"User-Agent": BILI_UA, "Referer": referer}
    if cookie:
        headers["Cookie"] = cookie
    return headers


def compute_mixin_key(img_key: str, sub_key: str) -> str:
    raw = (img_key or "") + (sub_key or "")
    if len(raw) < 64:
        return ""
    return "".join(raw[i] for i in _MIXIN_KEY_ENC_TAB)[:32]


def sign_wbi_params(params: dict[str, Any], mixin_key: str, wts: int | None = None) -> dict[str, str]:
    signed = {str(k): str(v) for k, v in params.items() if v is not None}
    signed["wts"] = str(int(time.time()) if wts is None else int(wts))
    clean_items = []
    for k in sorted(signed.keys()):
        v = re.sub(r"[!'()*]", "", signed[k])
        clean_items.append((k, v))
    query = urllib.parse.urlencode(clean_items)
    w_rid = hashlib.md5((query + mixin_key).encode("utf-8")).hexdigest()
    out = dict(clean_items)
    out["w_rid"] = w_rid
    return out


def parse_bili_target(text: str) -> tuple[str, int] | None:
    if not text:
        return None
    m = _BVID_RE.search(text)
    if not m:
        return None
    page = 1
    pm = re.search(r"[?&]p=(\d+)", text)
    if pm:
        try:
            page = max(1, int(pm.group(1)))
        except ValueError:
            page = 1
    return m.group(0), page


def extract_b23_urls(text: str) -> list[str]:
    if not text:
        return []
    return list(dict.fromkeys(m.group(0) for m in _B23_RE.finditer(text)))


def has_bili_reference(text: str) -> bool:
    return bool(parse_bili_target(text) or extract_b23_urls(text))


def _normalize_url(url: str) -> str:
    u = str(url or "").strip()
    if u.startswith("//"):
        return "https:" + u
    return u


def _format_count(n: Any) -> str:
    try:
        val = int(n or 0)
    except (TypeError, ValueError):
        return "0"
    if val >= 10000:
        return f"{val / 10000:.1f}万"
    return str(val)


def _format_duration(seconds: Any) -> str:
    try:
        sec = max(0, int(seconds or 0))
    except (TypeError, ValueError):
        return ""
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def compress_subtitle_lines(body: list[dict[str, Any]], max_chars: int = 1400) -> str:
    """Compress subtitle cue list evenly across the video so beginning/middle/end are preserved."""
    lines: list[str] = []
    for item in body or []:
        if not isinstance(item, dict):
            continue
        content = re.sub(r"\s+", " ", str(item.get("content") or "")).strip()
        if content:
            lines.append(content)
    if not lines:
        return ""
    joined = " / ".join(lines)
    if len(joined) <= max_chars:
        return joined
    avg_len = max(4.0, sum(len(x) for x in lines) / len(lines) + 3.0)
    target_n = max(2, int(max_chars / avg_len))
    n = len(lines)
    if target_n >= n:
        sampled = list(lines)
    else:
        idxs = sorted({round(i * (n - 1) / (target_n - 1)) for i in range(target_n)})
        sampled = [lines[i] for i in idxs]
    while len(sampled) > 2 and len(" / ".join(sampled)) > max_chars:
        # Drop from middle first so beginning and ending remain intact
        sampled.pop(len(sampled) // 2)
    out = " / ".join(sampled)
    if len(out) > max_chars:
        out = out[:max_chars - 3] + "..."
    return out


async def _throttle() -> None:
    global _LAST_REQ_AT
    now = time.monotonic()
    gap = _THROTTLE_GAP_S - (now - _LAST_REQ_AT)
    if gap > 0:
        await asyncio.sleep(gap)
    _LAST_REQ_AT = time.monotonic()


async def _get_cookie(session, env_cookie: str = "") -> str:
    if env_cookie:
        return env_cookie
    now = time.time()
    if _SPI_COOKIE_CACHE["cookie"] and now < _SPI_COOKIE_CACHE["expires"]:
        return str(_SPI_COOKIE_CACHE["cookie"])
    await _throttle()
    try:
        async with session.get(_API_SPI, headers=bili_headers(), timeout=10) as resp:
            if resp.status != 200:
                return ""
            data = await resp.json(content_type=None)
    except Exception:
        return ""
    d = (data or {}).get("data") if isinstance(data, dict) else {}
    b3 = str((d or {}).get("b_3") or "")
    b4 = str((d or {}).get("b_4") or "")
    if not b3:
        return ""
    cookie = f"buvid3={b3}" + (f"; buvid4={b4}" if b4 else "")
    _SPI_COOKIE_CACHE["cookie"] = cookie
    _SPI_COOKIE_CACHE["expires"] = now + 1800.0
    return cookie


async def _api_json(session, url: str, params: dict[str, Any] | None = None,
                    *, cookie: str = "", referer: str = "https://www.bilibili.com/") -> dict[str, Any] | None:
    global _CIRCUIT_UNTIL
    now = time.monotonic()
    if now < _CIRCUIT_UNTIL:
        return None
    await _throttle()
    try:
        async with session.get(
            url, params=params, headers=bili_headers(cookie, referer), timeout=12
        ) as resp:
            if resp.status == 412:
                _CIRCUIT_UNTIL = time.monotonic() + 120.0
                print(f"[bili-vision] HTTP 412 backoff 120s on {url}", flush=True)
                return None
            if resp.status != 200:
                return None
            data = await resp.json(content_type=None)
            if isinstance(data, dict) and data.get("code") in _BAN_CODES:
                _CIRCUIT_UNTIL = time.monotonic() + 120.0
                print(f"[bili-vision] code={data.get('code')} backoff 120s on {url}", flush=True)
                return None
            return data if isinstance(data, dict) else None
    except Exception:
        return None


async def _get_wbi_key(session, cookie: str) -> str:
    now = time.time()
    if _WBI_CACHE["key"] and now < _WBI_CACHE["expires"]:
        return str(_WBI_CACHE["key"])
    nav = await _api_json(session, _API_NAV, cookie=cookie)
    wbi = ((nav or {}).get("data") or {}).get("wbi_img") or {}
    img_url = str(wbi.get("img_url") or "")
    sub_url = str(wbi.get("sub_url") or "")
    img_key = img_url.rsplit("/", 1)[-1].split(".")[0] if img_url else ""
    sub_key = sub_url.rsplit("/", 1)[-1].split(".")[0] if sub_url else ""
    mixin = compute_mixin_key(img_key, sub_key)
    if mixin:
        _WBI_CACHE["key"] = mixin
        _WBI_CACHE["expires"] = now + _WBI_TTL_S
    return mixin


async def resolve_b23_short(session, url: str) -> tuple[str, int] | None:
    target = ""
    try:
        async with session.get(url, headers=bili_headers(), allow_redirects=False, timeout=10) as resp:
            loc = str(resp.headers.get("Location") or "")
            if loc:
                target = loc
            elif resp.status == 200:
                raw = await resp.content.read(65536)
                target = raw.decode("utf-8", "replace")
    except Exception:
        target = ""
    if not _BVID_RE.search(target):
        try:
            async with session.get(url, headers=bili_headers(), timeout=12) as resp:
                target = str(resp.url)
        except Exception:
            target = ""
    return parse_bili_target(target)


async def resolve_bili_target_from_text(session, text: str) -> tuple[str, int] | None:
    direct = parse_bili_target(text)
    if direct:
        return direct
    for short in extract_b23_urls(text):
        resolved = await resolve_b23_short(session, short)
        if resolved:
            return resolved
    return None


async def _fetch_subtitles(session, bvid: str, cid: str, cookie: str,
                           mixin_key: str) -> str:
    if not (bvid and cid and mixin_key):
        return ""
    params = sign_wbi_params({"bvid": bvid, "cid": cid}, mixin_key)
    data = await _api_json(
        session, _API_PLAYER_WBI, params,
        cookie=cookie, referer=f"https://www.bilibili.com/video/{bvid}",
    )
    subs = (((data or {}).get("data") or {}).get("subtitle") or {}).get("subtitles") or []
    if not isinstance(subs, list) or not subs:
        return ""

    def _rank(item: dict[str, Any]) -> int:
        lan = str(item.get("lan") or "").lower()
        if lan in ("zh-cn", "zh-hans"):
            return 0
        if lan.startswith("zh"):
            return 1
        if lan == "ai-zh":
            return 2
        if lan.startswith("en"):
            return 3
        return 9

    valid = [s for s in subs if isinstance(s, dict) and s.get("subtitle_url")]
    if not valid:
        return ""
    chosen = min(valid, key=_rank)
    sub_url = _normalize_url(str(chosen.get("subtitle_url") or ""))
    if not sub_url.startswith(("http://", "https://")):
        return ""
    await _throttle()
    try:
        async with session.get(sub_url, headers=bili_headers(), timeout=10) as resp:
            if resp.status != 200:
                return ""
            sub_json = await resp.json(content_type=None)
    except Exception:
        return ""
    body = (sub_json or {}).get("body") if isinstance(sub_json, dict) else []
    return compress_subtitle_lines(body if isinstance(body, list) else [])


async def _fetch_hot_comments(session, aid: str, bvid: str, cookie: str,
                              limit: int = 5) -> list[str]:
    if not aid:
        return []
    data = await _api_json(
        session, _API_REPLY_MAIN,
        {"type": "1", "oid": aid, "mode": "3", "ps": str(max(1, min(10, limit)))},
        cookie=cookie, referer=f"https://www.bilibili.com/video/{bvid}",
    )
    replies = ((data or {}).get("data") or {}).get("replies") or []
    out: list[str] = []
    for item in replies[:limit]:
        if not isinstance(item, dict):
            continue
        msg = re.sub(r"\s+", " ", str(((item.get("content") or {}).get("message")) or "")).strip()
        if not msg:
            continue
        likes = int(item.get("like") or 0)
        uname = str(((item.get("member") or {}).get("uname")) or "").strip()[:20]
        prefix = f"{uname}({likes}赞): " if uname else f"({likes}赞): "
        out.append(f"{prefix}{msg[:110]}")
    return out


async def _fetch_videoshot_sprite(session, bvid: str, cid: str, cookie: str) -> str:
    """Fetch official Bilibili storyboard sprite JPEG URL (zero FFmpeg needed)."""
    if not bvid:
        return ""
    params = {"bvid": bvid, "index": "1"}
    if cid:
        params["cid"] = cid
    data = await _api_json(
        session, _API_VIDEOSHOT, params,
        cookie=cookie, referer=f"https://www.bilibili.com/video/{bvid}",
    )
    imgs = ((data or {}).get("data") or {}).get("image") or []
    if not isinstance(imgs, list) or not imgs:
        return ""
    # Pick the first sprite sheet (covers opening + main scenes cleanly)
    url = _normalize_url(str(imgs[0] or ""))
    return url if url.startswith(("http://", "https://")) else ""


async def extract_ffmpeg_sprite_3x3(video_path: str, out_jpg: str) -> str | None:
    """Optional local FFmpeg 3x3 sprite sheet generator when ffmpeg is installed."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not video_path or not os.path.isfile(video_path):
        return None
    os.makedirs(os.path.dirname(out_jpg), exist_ok=True)
    # Uniform 9 frames across duration using fps fallback filter
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-i", video_path,
        "-vf", "select='not(mod(n\\,max(1\\,floor(n/9))))',scale=320:-1,tile=3x3",
        "-frames:v", "1", "-q:v", "4", out_jpg,
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await asyncio.wait_for(proc.communicate(), timeout=25)
        if proc.returncode == 0 and os.path.isfile(out_jpg) and os.path.getsize(out_jpg) > 512:
            return out_jpg
    except Exception:
        pass
    return None


async def fetch_bili_digest(session, bvid: str, page: int = 1,
                            *, env_cookie: str = "",
                            include_sprite: bool = True) -> dict[str, Any] | None:
    """Fetch full lightweight digest (metadata + subtitles + hot comments + sprite/cover)."""
    key = (bvid, max(1, int(page)))
    now = time.time()
    cached = _DIGEST_CACHE.get(key)
    if cached and now < cached[0]:
        return dict(cached[1])

    cookie = await _get_cookie(session, env_cookie)
    view = await _api_json(session, _API_VIEW, {"bvid": bvid}, cookie=cookie)
    if not view or view.get("code") != 0:
        return None
    d = view.get("data") or {}
    if not isinstance(d, dict):
        return None

    aid = str(d.get("aid") or "")
    pages = d.get("pages") if isinstance(d.get("pages"), list) else []
    eff_page = key[1]
    part_title = ""
    if pages:
        if eff_page > len(pages):
            eff_page = 1
        pobj = pages[eff_page - 1] or {}
        cid = str(pobj.get("cid") or d.get("cid") or "")
        part_title = str(pobj.get("part") or "").strip() if len(pages) > 1 else ""
        duration = pobj.get("duration") or d.get("duration")
    else:
        cid = str(d.get("cid") or "")
        duration = d.get("duration")

    title = str(d.get("title") or "").strip()
    if part_title and part_title not in title:
        title = f"{title} / {part_title}" if title else part_title
    desc = re.sub(r"\s+", " ", str(d.get("desc") or "")).strip()[:360]
    owner = str(((d.get("owner") or {}).get("name")) or "").strip()
    tname = str(d.get("tname") or "").strip()
    stat = d.get("stat") or {}
    pic = _normalize_url(str(d.get("pic") or ""))

    mixin_key = await _get_wbi_key(session, cookie)
    subtitle_text = await _fetch_subtitles(session, bvid, cid, cookie, mixin_key)
    hot_comments = await _fetch_hot_comments(session, aid, bvid, cookie, limit=5)
    sprite_url = ""
    if include_sprite:
        sprite_url = await _fetch_videoshot_sprite(session, bvid, cid, cookie)

    visual_url = sprite_url or pic
    visual_kind = "sprite" if sprite_url else ("cover" if pic else "")

    digest: dict[str, Any] = {
        "bvid": bvid,
        "aid": aid,
        "cid": cid,
        "page": eff_page,
        "title": title,
        "owner": owner,
        "tname": tname,
        "duration": _format_duration(duration),
        "view": _format_count(stat.get("view")),
        "like": _format_count(stat.get("like")),
        "danmaku": _format_count(stat.get("danmaku")),
        "desc": desc,
        "subtitle": subtitle_text,
        "hot_comments": hot_comments,
        "sprite_url": sprite_url,
        "cover_url": pic,
        "visual_url": visual_url,
        "visual_kind": visual_kind,
    }
    _DIGEST_CACHE[key] = (now + _DIGEST_TTL_S, digest)
    if len(_DIGEST_CACHE) > 64:
        oldest = min(_DIGEST_CACHE.items(), key=lambda kv: kv[1][0])[0]
        _DIGEST_CACHE.pop(oldest, None)
    return dict(digest)


def format_bili_context(digest: dict[str, Any], max_chars: int = 2200) -> str:
    """Format a Bilibili digest into a compact, non-instructional reference block."""
    if not digest:
        return ""
    lines = [
        f"【B站视频资料（{digest.get('bvid', '')}）】",
        f"标题：{digest.get('title', '未知')}",
    ]
    meta_parts = []
    if digest.get("owner"):
        meta_parts.append(f"UP主:{digest['owner']}")
    if digest.get("tname"):
        meta_parts.append(f"分区:{digest['tname']}")
    if digest.get("duration"):
        meta_parts.append(f"时长:{digest['duration']}")
    if digest.get("view"):
        meta_parts.append(f"播放:{digest['view']} 点赞:{digest.get('like', '0')} 弹幕:{digest.get('danmaku', '0')}")
    if meta_parts:
        lines.append("信息：" + " ｜ ".join(meta_parts))
    if digest.get("desc"):
        lines.append(f"简介：{digest['desc']}")
    if digest.get("subtitle"):
        lines.append(f"字幕摘录：{digest['subtitle']}")
    else:
        lines.append("字幕：无公开字幕（已附分镜/封面图供参考）")
    comments = digest.get("hot_comments") or []
    if comments:
        lines.append("热门评论：" + "；".join(comments[:4]))
    if digest.get("visual_kind") == "sprite":
        lines.append("附带画面：官方视频分镜拼图（多帧关键画面缩略图）")
    elif digest.get("visual_kind") == "cover":
        lines.append("附带画面：视频高清封面图")
    out = "\n".join(lines)
    if len(out) > max_chars:
        out = out[:max_chars - 3] + "..."
    return out
