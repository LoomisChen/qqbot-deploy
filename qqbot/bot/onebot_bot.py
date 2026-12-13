"""Group-chat LLM bot for a OneBot v11 protocol endpoint (waylay / New QQbot).

Sees *every* group message, decides when to speak:
  * always answers when @-mentioned
  * otherwise joins in randomly with reply_prob, at most once every min_interval
  * always answers private (C2C) messages

Per-group personas, three layers (later wins):
  1. env defaults (BOT_NAME/SYSTEM_PROMPT/REPLY_PROB/MIN_INTERVAL)
  2. PERSONAS_FILE (/app/personas.json) — default + per-group
  3. runtime owner overrides (DATA_DIR/persona_overrides.json) — written by the
     bot when its owner issues a command in a group

Named persona library: every *.md under DATA_DIR/personas/ is a ready-made
character. The first "# name" line is its display name, the rest is the prompt.
Owner switches with "切换人格：<name>" (or "换人设：<name>"), and
"人格库" lists what is available. The switch is stored per group in the
overrides file, so it survives restarts and stays scoped to that chat.

Owner: OWNER_QQ is a comma separated list of QQ numbers. Only those accounts can
change the persona; commands are parsed deterministically (not by the model).

Env:
  ONEBOT_WS / API_KEY / BASE_URL / MODEL
  BOT_NAME / SYSTEM_PROMPT / REPLY_PROB / MIN_INTERVAL / HISTORY_SIZE
  GROUP_WHITELIST / PERSONAS_FILE / DATA_DIR / PERSONA_DIR / OWNER_QQ
  ENABLE_SEARCH / SEARCH_ON_AT / SEARCH_KEYWORDS
"""

import asyncio
import base64
import json
import os
import random
import re
import time

import aiohttp
from openai import AsyncOpenAI

WS_URL = os.getenv("ONEBOT_WS", "ws://127.0.0.1:3001")
API_KEY = os.getenv("API_KEY", "").strip()
BASE_URL = os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1").strip()
MODEL = os.getenv("MODEL", "qwen3.8-flash").strip()
BOT_NAME = os.getenv("BOT_NAME", "小无").strip()
SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT",
    f"你是QQ群里的一个普通成员，网名叫{BOT_NAME}。说话简短、口语化、自然，"
    "像真人聊天，不要自称AI或助手，不要长篇大论，一般不超过60字。",
).strip()
REPLY_PROB = float(os.getenv("REPLY_PROB", "0.15"))
MIN_INTERVAL = float(os.getenv("MIN_INTERVAL", "25"))
HISTORY_SIZE = int(os.getenv("HISTORY_SIZE", "30"))
WHITELIST = {g.strip() for g in os.getenv("GROUP_WHITELIST", "").split(",") if g.strip()}
PERSONAS_FILE = os.getenv("PERSONAS_FILE", "/app/personas.json").strip()
DATA_DIR = os.getenv("DATA_DIR", "/app/data").strip()
OVERRIDES_FILE = os.path.join(DATA_DIR, "persona_overrides.json")
PERSONA_DIR = os.getenv("PERSONA_DIR", os.path.join(DATA_DIR, "personas")).strip()

ENABLE_SEARCH = os.getenv("ENABLE_SEARCH", "true").strip().lower() != "false"
SEARCH_ON_AT = os.getenv("SEARCH_ON_AT", "true").strip().lower() != "false"
SEARCH_KEYWORDS = [
    k.strip() for k in os.getenv(
        "SEARCH_KEYWORDS",
        "查一下,查查,搜一下,搜搜,帮我查,搜索,最新,新闻,天气,气温,几点,多少钱,"
        "在哪,是谁,几号",
    ).split(",") if k.strip()
]

OWNER_QQ = {q.strip() for q in os.getenv("OWNER_QQ", "").split(",") if q.strip()}

# --- vision: read the pictures people post in the group ---
ENABLE_VISION = os.getenv("ENABLE_VISION", "true").strip().lower() != "false"
VISION_MODEL = os.getenv("VISION_MODEL", "").strip() or MODEL
VISION_MAX_IMAGES = int(os.getenv("VISION_MAX_IMAGES", "1"))
VISION_MAX_BYTES = int(os.getenv("VISION_MAX_BYTES", str(6 * 1024 * 1024)))

llm = AsyncOpenAI(api_key=API_KEY or "sk-not-configured", base_url=BASE_URL)

SEARCH_HINT = ("（这次附带了实时搜索结果，务必以搜索结果为准；结果里没有的就说不清楚，"
               "不要凭印象编造天气、新闻、价格这类实时信息。）")

histories: dict[str, list[str]] = {}
last_spoke: dict[str, float] = {}
self_id: int = 0

_personas_cache: dict = {}
_personas_mtime: float = -1.0
_overrides_cache: dict = {}
_overrides_mtime: float = -1.0
_library_cache: dict = {}
_library_stamp: tuple = ()

BASE_PERSONA = {
    "name": BOT_NAME,
    "prompt": SYSTEM_PROMPT,
    "reply_prob": REPLY_PROB,
    "min_interval": MIN_INTERVAL,
    "search": None,           # None = follow the global ENABLE_SEARCH gate
}

# --- owner commands (deterministic; anchored so casual chat never triggers them) ---
CMD_SET_PROMPT = re.compile(
    r"^\s*[/#]?\s*(?:改|换|设|设置|调整)?\s*"
    r"(?:人格|人设|性格|设定)\s*(?:改成|设为|变成|修改为|[:：]|　|\s)\s*(.+)$", re.S)
CMD_SET_NAME = re.compile(r"^\s*[/#]?\s*(?:改|换|设置)?\s*(?:名字|昵称|网名|名)\s*"
                          r"(?:改成|设为|叫|[:：]|　|\s)\s*(\S{1,20})\s*$")
CMD_SHOW = re.compile(r"^\s*[/#]?\s*(?:你的人格|你的设定|当前人格|人格|人设)\s*[?？]?\s*$")
CMD_RESET = re.compile(r"^\s*[/#]?\s*(?:重置人格|重置人设|恢复默认|恢复原样|忘了吧|初始化)\s*$")
CMD_USE_PERSONA = re.compile(
    r"^\s*[/#]?\s*(?:切换|换|用|套用|使用)\s*(?:人格|人设)\s*"
    r"(?:成|为|到)?\s*(?:[:：]|　|\s)\s*(\S{1,30})\s*$")
CMD_LIST_PERSONAS = re.compile(
    r"^\s*[/#]?\s*(?:人格库|人设库|有哪些人设|有哪些人格|列一下人设|列出人设|人设列表)\s*[?？]?\s*$")
CMD_MUTE = re.compile(r"^\s*[/#]?\s*(?:闭嘴|别说话|安静点|少说话|不爱说话|别插话)\s*$")
CMD_ACTIVE = re.compile(r"^\s*[/#]?\s*(?:活跃点|多说点|话多点|积极点|多说说话)\s*$")
COMMAND_HINT = re.compile(r"人格|人设|性格|设定|改名|闭嘴|恢复默认|活跃点|安静点|人格库|换人设|切换人格")


def _load_json_cached(path: str, cache_attr: str, mtime_attr: str) -> dict:
    """Read a JSON file, re-reading only when its mtime changes."""
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    if mtime == globals()[mtime_attr]:
        return globals()[cache_attr]
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        data = data if isinstance(data, dict) else {}
        print(f"[bot] loaded {path}", flush=True)
    except Exception as exc:
        print(f"[bot] failed to read {path} ({type(exc).__name__}: {exc})", flush=True)
        data = {}
    globals()[cache_attr] = data
    globals()[mtime_attr] = mtime
    return data


def load_personas() -> dict:
    return _load_json_cached(PERSONAS_FILE, "_personas_cache", "_personas_mtime")


def load_persona_library() -> dict:
    """Named personas from PERSONA_DIR/*.md, cached on the directory's mtimes.

    The first "# 名字" line becomes the display name; the remaining text is the
    system prompt. Edit or drop a file and the next message picks it up.
    """
    global _library_cache, _library_stamp
    try:
        names = sorted(f for f in os.listdir(PERSONA_DIR) if f.endswith(".md"))
    except OSError:
        _library_cache, _library_stamp = {}, ()
        return {}
    try:
        stamp = tuple((n, os.path.getmtime(os.path.join(PERSONA_DIR, n))) for n in names)
    except OSError:
        stamp = ()
    if stamp == _library_stamp:
        return _library_cache

    library: dict[str, str] = {}
    for fname in names:
        path = os.path.join(PERSONA_DIR, fname)
        try:
            with open(path, encoding="utf-8") as fh:
                raw = fh.read().strip()
        except Exception as exc:
            print(f"[bot] failed to read persona {fname} ({type(exc).__name__}: {exc})", flush=True)
            continue
        display = os.path.splitext(fname)[0]
        if raw.startswith("# "):
            head, _, rest = raw.partition("\n")
            display = head[2:].strip() or display
            raw = rest.strip()
        if raw:
            library[display] = raw
    _library_cache, _library_stamp = library, stamp
    print(f"[bot] persona library: {', '.join(library) or '(empty)'}", flush=True)
    return library


def match_library_name(library: dict, wanted: str) -> str | None:
    """Exact match first, then case-insensitive, then prefix."""
    if wanted in library:
        return wanted
    low = wanted.casefold()
    for name in library:
        if name.casefold() == low:
            return name
    for name in library:
        if name.casefold().startswith(low) or low.startswith(name.casefold()):
            return name
    return None


def load_overrides() -> dict:
    return _load_json_cached(OVERRIDES_FILE, "_overrides_cache", "_overrides_mtime")


def save_overrides(data: dict) -> None:
    global _overrides_cache, _overrides_mtime
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = OVERRIDES_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, OVERRIDES_FILE)
    _overrides_cache = data
    try:
        _overrides_mtime = os.path.getmtime(OVERRIDES_FILE)
    except OSError:
        _overrides_mtime = -1.0


def persona_for(group_id: str) -> dict:
    """Merge env defaults <- personas.json <- runtime owner overrides."""
    merged = dict(BASE_PERSONA)
    personas = load_personas()
    overrides = load_overrides()
    layers = [
        personas.get("default") or {},
        (personas.get("groups") or {}).get(group_id) or {},
        (overrides.get("groups") or {}).get(group_id) or {},
    ]
    for layer in layers:
        for key in merged:
            if key in layer and layer[key] is not None:
                merged[key] = layer[key]
    merged["reply_prob"] = float(merged["reply_prob"])
    merged["min_interval"] = float(merged["min_interval"])
    return merged


def is_owner(uid) -> bool:
    return bool(OWNER_QQ) and str(uid) in OWNER_QQ


def describe_persona(p: dict) -> str:
    search = "跟随全局" if p["search"] is None else ("开" if p["search"] else "关")
    return (f"我现在叫「{p['name']}」，插话概率 {p['reply_prob']:.0%}，"
            f"同群冷却 {p['min_interval']:.0f} 秒，联网 {search}。\n"
            f"设定：{p['prompt'][:120]}")


def _override_bucket(group_id: str) -> dict:
    """Mutable dict for one group inside the overrides file."""
    data = dict(load_overrides())
    groups = dict(data.get("groups") or {})
    bucket = dict(groups.get(group_id) or {})
    groups[group_id] = bucket
    data["groups"] = groups
    return data, bucket


def handle_owner_command(group_id: str, text: str) -> str | None:
    """Apply an owner command. Returns the confirmation text, or None if not a command."""
    text = text.strip()
    if not text or len(text) > 400:
        return None

    current = persona_for(group_id)
    library = load_persona_library()

    if CMD_LIST_PERSONAS.match(text):
        if not library:
            return "人格库是空的。把 .md 丢进 data/personas/ 就会自动出现。"
        names = "、".join(library)
        return f"人格库：{names}\n现在用的是「{current['name']}」，说「切换人格：名字」来换。"

    m = CMD_USE_PERSONA.match(text)
    if m:
        wanted = m.group(1).strip(" ：:，,。")
        name = match_library_name(library, wanted)
        if name:
            data, bucket = _override_bucket(group_id)
            bucket["name"] = name
            bucket["prompt"] = library[name]
            save_overrides(data)
            print(f"[bot] owner switched persona for {group_id}: "
                  f"{name} ({len(library[name])} chars)", flush=True)
            return f"好，我是「{name}」了。\n（{len(library[name])} 字人格，只在这个会话生效，说「恢复默认」换回去）"
        if wanted in ("默认", "默认人格", "千问", "恢复默认", "default"):
            data = dict(load_overrides())
            groups = dict(data.get("groups") or {})
            bucket = dict(groups.get(group_id) or {})
            bucket.pop("prompt", None)
            bucket.pop("name", None)
            if bucket:
                groups[group_id] = bucket
            else:
                groups.pop(group_id, None)
            data["groups"] = groups
            save_overrides(data)
            base = persona_for(group_id)
            return f"好，换回默认的「{base['name']}」。"
        # Not a library name.  Long text is much more likely a persona description
        # ("换人格：你是……"), so fall through to CMD_SET_PROMPT below; only short
        # unknown tokens are treated as a mistaken library name.
        if len(wanted) < 6:
            return f"人格库里没有「{wanted}」。现有：{'、'.join(library) or '（空）'}"
    m = CMD_SET_PROMPT.match(text)
    if m:
        prompt = m.group(1).strip(" ：:，,")
        if len(prompt) < 4:
            return "人格设定太短了，多说点细节我才好演。"
        data, bucket = _override_bucket(group_id)
        bucket["prompt"] = prompt
        save_overrides(data)
        print(f"[bot] owner set persona for {group_id}: {prompt[:60]}", flush=True)
        return f"好，这个群的我现在是：{prompt[:80]}{'…' if len(prompt) > 80 else ''}\n(只在这个群生效)"

    m = CMD_SET_NAME.match(text)
    if m:
        name = m.group(1).strip()
        data, bucket = _override_bucket(group_id)
        bucket["name"] = name
        save_overrides(data)
        print(f"[bot] owner set name for {group_id}: {name}", flush=True)
        return f"行，这个群里我叫「{name}」了。"

    if CMD_MUTE.match(text):
        data, bucket = _override_bucket(group_id)
        bucket["reply_prob"] = 0.0
        save_overrides(data)
        return "好，我不主动插话了，@我我才说。"

    if CMD_ACTIVE.match(text):
        data, bucket = _override_bucket(group_id)
        bucket["reply_prob"] = 0.35
        bucket["min_interval"] = 12
        save_overrides(data)
        return "行，我活跃点，35% 概率接话，12 秒冷却。"

    if CMD_RESET.match(text):
        data = dict(load_overrides())
        groups = dict(data.get("groups") or {})
        groups.pop(group_id, None)
        data["groups"] = groups
        save_overrides(data)
        base = persona_for(group_id)
        return f"好，重置了。现在是默认设定：「{base['name']}」{base['prompt'][:40]}…"

    if CMD_SHOW.match(text):
        extra = f"\n人设库：{'、'.join(library)}（说「切换人格：名字」换）" if library else ""
        return describe_persona(current) + extra

    return None


def extract_text(segments) -> tuple[str, bool]:
    """Return (plain text, mentioned_me) from a OneBot message array."""
    text, mentioned, _ = extract_content(segments)
    return text, mentioned


def extract_content(segments) -> tuple[str, bool, list[str]]:
    """Return (plain text, mentioned_me, image urls) from a OneBot message array."""
    parts, mentioned, images = [], False, []
    for seg in segments or []:
        kind = seg.get("type")
        data = seg.get("data", {})
        if kind == "text":
            parts.append(data.get("text", ""))
        elif kind == "at":
            qq = str(data.get("qq", ""))
            if qq == str(self_id):
                mentioned = True
            else:
                parts.append(f"@{data.get('name') or qq} ")
        elif kind == "image":
            url = data.get("url") or data.get("file") or ""
            if isinstance(url, str) and url.startswith(("http://", "https://")):
                images.append(url)
            else:
                print(f"[bot] image segment without http url: {str(data)[:200]}", flush=True)
            parts.append("[图片]")
        elif kind == "face":
            parts.append("[表情]")
    return "".join(parts).strip(), mentioned, images


async def fetch_image_data_uri(session, url: str) -> str | None:
    """Download one group image and turn it into a data: URI for the model."""
    try:
        async with session.get(url, timeout=25) as resp:
            if resp.status != 200:
                print(f"[bot] image http {resp.status}: {url[:80]}", flush=True)
                return None
            raw = await resp.content.read(VISION_MAX_BYTES + 1)
            if len(raw) > VISION_MAX_BYTES:
                print(f"[bot] image too big (> {VISION_MAX_BYTES} B), skipped", flush=True)
                return None
            mime = (resp.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip()
            if not mime.startswith("image/"):
                mime = "image/jpeg"
            print(f"[bot] image ok {len(raw)} B {mime}", flush=True)
            return f"data:{mime};base64," + base64.b64encode(raw).decode()
    except Exception as exc:
        print(f"[bot] image fetch failed: {type(exc).__name__}: {exc}", flush=True)
        return None


def wants_web(text: str, mentioned: bool, allow_search=None) -> bool:
    if allow_search is False:
        return False
    if not ENABLE_SEARCH:
        return False
    if mentioned and SEARCH_ON_AT:
        return True
    return any(k in text for k in SEARCH_KEYWORDS)


def search_kwargs(use_search: bool) -> dict:
    """enable_search must be paired with forced_search, otherwise qwen may
    silently skip searching and just hallucinate (prompt_tokens ~115 vs ~8900)."""
    if not use_search:
        return {}
    return {"extra_body": {
        "enable_search": True,
        "search_options": {"forced_search": True, "enable_source": False},
    }}


async def send(ws, action: str, params: dict) -> None:
    payload = {"action": action, "params": params, "echo": str(time.time())}
    await ws.send_str(json.dumps(payload, ensure_ascii=False))


async def decide_and_reply(ws, key: str, transcript: list[str], force: bool,
                           use_search: bool, persona: dict,
                           images: list[str] | None = None) -> None:
    now = time.time()
    if not force:
        if now - last_spoke.get(key, 0) < persona["min_interval"]:
            return
        if random.random() > persona["reply_prob"]:
            return

    convo = "\n".join(transcript[-HISTORY_SIZE:])
    system_prompt = persona["prompt"] + (SEARCH_HINT if use_search else "")

    use_vision = bool(images) and ENABLE_VISION
    model = VISION_MODEL if use_vision else MODEL
    if use_vision:
        user_content = None
        parts = [{"type": "text",
                  "text": f"群聊记录：\n{convo}\n\n（最新一条是图片，图在下面）"
                          f"看一下图，用你的口吻接一句，别描述图片，直接像群友那样反应。"}]
        async with aiohttp.ClientSession() as sess:
            for url in (images or [])[:VISION_MAX_IMAGES]:
                uri = await fetch_image_data_uri(sess, url)
                if uri:
                    parts.append({"type": "image_url", "image_url": {"url": uri}})
        if len(parts) > 1:
            user_content = parts
        else:
            use_vision = False
            model = MODEL
    if user_content is None:
        user_content = f"群聊记录：\n{convo}\n\n请接着聊一句。"

    try:
        resp = await llm.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            temperature=0.9,
            timeout=90,
            **search_kwargs(use_search if not use_vision else False),
        )
        answer = (resp.choices[0].message.content or "").strip()
    except Exception as exc:
        print(f"[bot] LLM error: {type(exc).__name__}: {exc}", flush=True)
        return

    if not answer:
        return
    last_spoke[key] = now
    await send(ws, "send_group_msg", {
        "group_id": int(key.split(":")[1]),
        "message": [{"type": "text", "data": {"text": answer}}],
    })
    tags = persona["name"] + ("|web" if use_search and not use_vision else "") \
        + ("|pic" if use_vision else "")
    print(f"[bot] -> {key} [{tags}]: {answer[:100]}", flush=True)


async def handle_event(ws, event: dict) -> None:
    if event.get("post_type") != "message":
        return

    msg_type = event.get("message_type")
    text, mentioned, images = extract_content(event.get("message"))
    plain = text.replace("[图片]", "").replace("[表情]", "").strip()

    if msg_type == "group":
        gid = str(event.get("group_id"))
        if WHITELIST and gid not in WHITELIST:
            return
        uid = event.get("user_id")
        if uid == self_id:
            return
        if not plain and (not images or not ENABLE_VISION):
            return
        nickname = (event.get("sender") or {}).get("card") or \
                   (event.get("sender") or {}).get("nickname") or str(uid)
        key = f"group:{gid}"
        persona = persona_for(gid)

        # owner commands are deterministic and always answered
        if is_owner(uid):
            confirmation = handle_owner_command(gid, text)
            if confirmation:
                await send(ws, "send_group_msg", {
                    "group_id": int(gid),
                    "message": [{"type": "text", "data": {"text": confirmation}}],
                })
                print(f"[bot] -> {key} [owner-cmd]: {confirmation[:80]}", flush=True)
                return
        elif mentioned and COMMAND_HINT.search(text):
            await send(ws, "send_group_msg", {
                "group_id": int(gid),
                "message": [{"type": "text", "data": {"text": "这个得我主人说了算，你说了不算哦"}}],
            })
            print(f"[bot] -> {key} [refused {uid}]: persona change denied", flush=True)
            return

        histories.setdefault(key, []).append(f"{nickname}: {text}")
        del histories[key][:-HISTORY_SIZE * 2]
        print(f"[bot] <- {key} {nickname}: {text[:60]}"
              f"{' (@me)' if mentioned else ''}{f' [图x{len(images)}]' if images else ''}",
              flush=True)
        await decide_and_reply(ws, key, histories[key], force=mentioned,
                               use_search=wants_web(text, mentioned, persona["search"]),
                               persona=persona, images=images)

    elif msg_type == "private":
        uid = str(event.get("user_id"))
        if uid == str(self_id) or not text:
            return
        key = f"private:{uid}"
        print(f"[bot] <- {key} {text[:60]}", flush=True)

        if is_owner(uid):
            confirmation = handle_owner_command("__private__", text)
            if confirmation:
                await send(ws, "send_private_msg", {
                    "user_id": int(uid),
                    "message": [{"type": "text", "data": {"text": confirmation}}],
                })
                return

        histories.setdefault(key, []).append(f"对方: {text}")
        del histories[key][:-HISTORY_SIZE * 2]
        persona = persona_for("__private__")
        use_search = wants_web(text, True, persona["search"])
        try:
            resp = await llm.chat.completions.create(
                model=MODEL,
                messages=[
                    {"role": "system",
                     "content": persona["prompt"] + (SEARCH_HINT if use_search else "")},
                    {"role": "user", "content": text},
                ],
                temperature=0.8,
                timeout=60,
                **search_kwargs(use_search),
            )
            answer = (resp.choices[0].message.content or "").strip()
        except Exception as exc:
            print(f"[bot] LLM error: {type(exc).__name__}: {exc}", flush=True)
            return
        if answer:
            await send(ws, "send_private_msg", {
                "user_id": int(uid),
                "message": [{"type": "text", "data": {"text": answer}}],
            })
            print(f"[bot] -> {key} [{persona['name']}]: {answer[:100]}", flush=True)


async def run() -> None:
    global self_id
    backoff = 3
    while True:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.ws_connect(WS_URL, heartbeat=30) as ws:
                    print(f"[bot] connected to {WS_URL}", flush=True)
                    search_desc = ("off" if not ENABLE_SEARCH else
                                   f"on (on_at={SEARCH_ON_AT}, {len(SEARCH_KEYWORDS)} keywords)")
                    print(f"[bot] model={MODEL} search={search_desc} "
                          f"personas={PERSONAS_FILE} "
                          f"owner={','.join(sorted(OWNER_QQ)) or '(none)'} "
                          f"vision={'on:' + VISION_MODEL if ENABLE_VISION else 'off'}",
                          flush=True)
                    backoff = 3
                    await send(ws, "get_login_info", {})
                    async for msg in ws:
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            continue
                        try:
                            data = json.loads(msg.data)
                        except json.JSONDecodeError:
                            continue
                        if data.get("post_type"):
                            await handle_event(ws, data)
                        elif data.get("retcode") == 0 and \
                                (data.get("data") or {}).get("user_id"):
                            self_id = int(data["data"]["user_id"])
                            print(f"[bot] logged in as {self_id} "
                                  f"({data['data'].get('nickname')})", flush=True)
        except Exception as exc:
            print(f"[bot] ws error: {type(exc).__name__}: {exc}; retry in {backoff}s",
                  flush=True)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)


if __name__ == "__main__":
    if not API_KEY:
        print("[bot] WARNING: API_KEY is empty — replies will fail until .env is filled",
              flush=True)
    asyncio.run(run())
