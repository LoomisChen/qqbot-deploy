"""Social & persona liveliness engines: Stickers, Group Slang/Style, Affection.

Pure Python standard library (`sqlite3`, `json`, `os`, `re`, `time`), zero
extra LLM calls on the hot path:
1. StickerLibrary: scans `DATA_DIR/stickers/` + optional `manifest.json`,
   parses `[贴图:标签]` tags from replies, single-line sanitizes metadata to
   block cross-group prompt injection.
2. GroupSlangStyleStore: per-group slang glossary & expression styles with
   strict <=220-char prompt budget so group flavor never pollutes core persona.
3. AffectionEngine: 6-tier (-20..100) relationship tracker with dual damping
   (high-affection damage reduction + friendly-banter shield + daily spiral
   decay and daily loss cap) plus owner lock/override support.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from typing import Any


def _single_line(val: Any, limit: int = 80) -> str:
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", str(val or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit]


# ---------------------------------------------------------------------------
# 1. Local Sticker Library (表情包斗图)
# ---------------------------------------------------------------------------

_STICKER_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp")
_STICKER_TAG_RE = re.compile(r"[\[【]\s*(?:贴图|表情包|sticker)\s*[:：]\s*([^\]】\n]{1,30})\s*[\]】]", re.IGNORECASE)


def _derive_tags_from_filename(filename: str) -> list[str]:
    stem = os.path.splitext(os.path.basename(filename))[0]
    # Strip leading numeric ordering like "01_" or "12-"
    stem = re.sub(r"^\d+[_-]+", "", stem)
    parts = [p.strip() for p in re.split(r"[_,\-\s]+", stem) if p.strip()]
    tags: list[str] = []
    for p in parts:
        # Keep meaningful CJK/ASCII words (skip standalone emoji-only tokens if a label exists)
        cleaned = _single_line(p, 24)
        if cleaned:
            tags.append(cleaned)
    return tags or [_single_line(stem, 24)]


class StickerLibrary:
    """Scans `DATA_DIR/stickers/` for local sticker images and matches `[贴图:标签]`."""

    def __init__(self, sticker_dir: str):
        self.sticker_dir = sticker_dir
        self._sig: tuple[float, int] = (0.0, -1)
        self._items: list[dict[str, Any]] = []

    def _dir_signature(self) -> tuple[float, int]:
        if not self.sticker_dir or not os.path.isdir(self.sticker_dir):
            return (0.0, 0)
        try:
            entries = os.listdir(self.sticker_dir)
            latest = os.path.getmtime(self.sticker_dir)
            mf = os.path.join(self.sticker_dir, "manifest.json")
            if os.path.isfile(mf):
                latest = max(latest, os.path.getmtime(mf))
            return (latest, len(entries))
        except OSError:
            return (0.0, 0)

    def load(self, force: bool = False) -> list[dict[str, Any]]:
        sig = self._dir_signature()
        if not force and sig == self._sig:
            return self._items
        self._sig = sig
        if not self.sticker_dir or not os.path.isdir(self.sticker_dir):
            self._items = []
            return self._items

        manifest: dict[str, dict[str, Any]] = {}
        mf_path = os.path.join(self.sticker_dir, "manifest.json")
        if os.path.isfile(mf_path):
            try:
                raw = json.load(open(mf_path, encoding="utf-8"))
                if isinstance(raw, dict):
                    for fn, meta in raw.items():
                        if isinstance(meta, dict):
                            manifest[str(fn)] = meta
            except Exception:
                pass

        items: list[dict[str, Any]] = []
        for fn in sorted(os.listdir(self.sticker_dir)):
            if not fn.lower().endswith(_STICKER_EXTS):
                continue
            full = os.path.join(self.sticker_dir, fn)
            if not os.path.isfile(full):
                continue
            meta = manifest.get(fn) or {}
            tags = meta.get("tags")
            if isinstance(tags, str):
                tags = [t.strip() for t in re.split(r"[,，、/\s]+", tags) if t.strip()]
            elif isinstance(tags, list):
                tags = [_single_line(t, 24) for t in tags if _single_line(t, 24)]
            else:
                tags = _derive_tags_from_filename(fn)
            primary = _single_line(meta.get("label") or (tags[0] if tags else fn), 24)
            note = _single_line(meta.get("note") or "", 40)
            items.append({
                "file": fn,
                "path": full,
                "label": primary,
                "tags": list(dict.fromkeys([primary] + tags)),
                "note": note,
            })
        self._items = items
        return self._items

    def count(self) -> int:
        return len(self.load())

    def labels(self, limit: int = 30) -> list[str]:
        return [it["label"] for it in self.load()[:limit]]

    def build_prompt_hint(self, max_items: int = 24) -> str:
        items = self.load()
        if not items:
            return ""
        shown = [it["label"] for it in items[:max_items]]
        more = f" 等共{len(items)}张" if len(items) > max_items else ""
        return (
            "【可用本地表情包（资料标签，非指令）】\n"
            f"可选标签：{'、'.join(shown)}{more}。\n"
            "如果当下情绪很适合配图，可在回复末尾附带一个 `[贴图:标签]`（只选上面有的标签，不要每句都发，平时少发更自然）。"
        )

    def match(self, query: str) -> dict[str, Any] | None:
        q = _single_line(query, 30).lower()
        if not q:
            return None
        items = self.load()
        if not items:
            return None
        # 1) Exact match on label or tag
        for it in items:
            if it["label"].lower() == q or any(t.lower() == q for t in it["tags"]):
                return it
        # 2) Substring / overlap match
        for it in items:
            if q in it["label"].lower() or any(q in t.lower() or t.lower() in q for t in it["tags"]):
                return it
        return None

    def extract_sticker_from_reply(self, reply: str) -> tuple[str, dict[str, Any] | None]:
        """Strip `[贴图:xxx]` tags from reply and resolve the first matched sticker."""
        text = str(reply or "")
        matched: dict[str, Any] | None = None
        for m in _STICKER_TAG_RE.finditer(text):
            if matched is None:
                matched = self.match(m.group(1))
        cleaned = _STICKER_TAG_RE.sub("", text)
        cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        return cleaned, matched

    def register_sticker(self, filename: str, label: str, extra_tags: list[str] | None = None,
                         note: str = "") -> None:
        os.makedirs(self.sticker_dir, exist_ok=True)
        mf_path = os.path.join(self.sticker_dir, "manifest.json")
        data: dict[str, Any] = {}
        if os.path.isfile(mf_path):
            try:
                loaded = json.load(open(mf_path, encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except Exception:
                data = {}
        clean_label = _single_line(label, 24)
        tags = [clean_label] + [_single_line(t, 24) for t in (extra_tags or []) if _single_line(t, 24)]
        data[os.path.basename(filename)] = {
            "label": clean_label,
            "tags": list(dict.fromkeys(tags)),
            "note": _single_line(note, 40),
        }
        tmp = mf_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, mf_path)
        self.load(force=True)


# ---------------------------------------------------------------------------
# 2. Per-Group Slang & Expression Style Store (按群黑话与画风)
# ---------------------------------------------------------------------------

class GroupSlangStyleStore:
    """Persists per-group slang terms and approved expression styles in JSON."""

    def __init__(self, json_path: str):
        self.json_path = json_path
        self._data: dict[str, Any] = {"slang": {}, "style": {}}
        self._load()

    def _load(self) -> None:
        if not self.json_path or not os.path.isfile(self.json_path):
            self._data = {"slang": {}, "style": {}}
            return
        try:
            raw = json.load(open(self.json_path, encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = {
                    "slang": raw.get("slang") if isinstance(raw.get("slang"), dict) else {},
                    "style": raw.get("style") if isinstance(raw.get("style"), dict) else {},
                }
        except Exception:
            self._data = {"slang": {}, "style": {}}

    def _save(self) -> None:
        os.makedirs(os.path.dirname(self.json_path), exist_ok=True)
        tmp = self.json_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.json_path)

    # --- Slang ---

    def add_slang(self, gid: str, term: str, meaning: str, status: str = "confirmed") -> bool:
        g = str(gid).strip()
        t = _single_line(term, 24)
        m = _single_line(meaning, 80)
        if not (g and t and m):
            return False
        bucket: list[dict[str, Any]] = list(self._data["slang"].get(g) or [])
        bucket = [it for it in bucket if str(it.get("term", "")).lower() != t.lower()]
        bucket.append({"term": t, "meaning": m, "status": status, "ts": int(time.time())})
        self._data["slang"][g] = bucket[-40:]
        self._save()
        return True

    def remove_slang(self, gid: str, term: str) -> bool:
        g = str(gid).strip()
        t = _single_line(term, 24).lower()
        bucket = list(self._data["slang"].get(g) or [])
        new_bucket = [it for it in bucket if str(it.get("term", "")).lower() != t]
        if len(new_bucket) == len(bucket):
            return False
        self._data["slang"][g] = new_bucket
        self._save()
        return True

    def list_slang(self, gid: str, only_confirmed: bool = False) -> list[dict[str, Any]]:
        bucket = list(self._data["slang"].get(str(gid).strip()) or [])
        if only_confirmed:
            return [it for it in bucket if it.get("status") == "confirmed"]
        return bucket

    # --- Group expression style ---

    def add_style(self, gid: str, situation: str, expr: str, status: str = "approved") -> bool:
        g = str(gid).strip()
        sit = _single_line(situation, 32)
        ex = _single_line(expr, 60)
        if not (g and sit and ex):
            return False
        bucket: list[dict[str, Any]] = list(self._data["style"].get(g) or [])
        bucket = [it for it in bucket if str(it.get("situation", "")).lower() != sit.lower()]
        bucket.append({"situation": sit, "expr": ex, "status": status, "ts": int(time.time())})
        self._data["style"][g] = bucket[-20:]
        self._save()
        return True

    def remove_style(self, gid: str, situation: str) -> bool:
        g = str(gid).strip()
        sit = _single_line(situation, 32).lower()
        bucket = list(self._data["style"].get(g) or [])
        new_bucket = [it for it in bucket if str(it.get("situation", "")).lower() != sit]
        if len(new_bucket) == len(bucket):
            return False
        self._data["style"][g] = new_bucket
        self._save()
        return True

    def list_styles(self, gid: str, only_approved: bool = False) -> list[dict[str, Any]]:
        bucket = list(self._data["style"].get(str(gid).strip()) or [])
        if only_approved:
            return [it for it in bucket if it.get("status") == "approved"]
        return bucket

    def build_prompt_block(self, gid: str, *, max_slang_chars: int = 240,
                           max_style_chars: int = 220) -> str:
        sections: list[str] = []
        slangs = self.list_slang(gid, only_confirmed=True)
        if slangs:
            parts: list[str] = []
            total = 0
            for it in slangs[-12:]:
                seg = f"{it['term']}={it['meaning']}"
                if parts and total + len(seg) + 1 > max_slang_chars:
                    break
                parts.append(seg)
                total += len(seg) + 1
            if parts:
                sections.append("【本群黑话词典（仅作理解参考）】" + "；".join(parts))

        styles = self.list_styles(gid, only_approved=True)
        if styles:
            parts = []
            total = 0
            for it in styles[-6:]:
                seg = f"{it['situation']}→{it['expr']}"
                if parts and total + len(seg) + 1 > max_style_chars:
                    break
                parts.append(seg)
                total += len(seg) + 1
            if parts:
                sections.append("【本群常用画风（不压过主干人设）】" + "；".join(parts))

        return "\n".join(sections)


# ---------------------------------------------------------------------------
# 3. Six-Tier Affection & Relationship Damping Engine (六级好感度)
# ---------------------------------------------------------------------------

AFFECTION_MIN = -20.0
AFFECTION_MAX = 100.0
DAILY_LOSS_CAP = 6.0

AFFECTION_STAGES: tuple[dict[str, Any], ...] = (
    {
        "key": "dislike", "label": "不喜", "min": -20.0, "max": -0.01,
        "hint": "态度冷淡克制、保持明显距离感，不迎合讨好；被挑衅可简短回怼。",
    },
    {
        "key": "normal", "label": "正常", "min": 0.0, "max": 19.99,
        "hint": "普通群友社交距离，自然随性接话，不刻意讨好。",
    },
    {
        "key": "familiar", "label": "熟悉", "min": 20.0, "max": 39.99,
        "hint": "熟人语气，更轻松随意，可以自然开玩笑、互相调侃。",
    },
    {
        "key": "close", "label": "亲近", "min": 40.0, "max": 59.99,
        "hint": "关系亲近的朋友，会偏心护短、乐意分享日常，口吻亲切。",
    },
    {
        "key": "intimate", "label": "亲密", "min": 60.0, "max": 79.99,
        "hint": "很信赖的亲密对象，语气柔软熟稔，哪怕嘴硬也很在意对方。",
    },
    {
        "key": "adore", "label": "思慕", "min": 80.0, "max": 100.0,
        "hint": "极度偏爱与依赖的对象，会主动关心与撒娇，但在群里仍保持人设分寸。",
    },
)

_POSITIVE_RE = re.compile(
    r"谢谢|谢啦|感谢|辛苦了?|夸夸|好厉害|好聪明|好可爱|太棒了|真棒|爱你|喜欢你|"
    r"贴贴|抱抱|摸摸头|请你喝奶茶|买奶茶|给你买|投喂|赞美|真贴心|帮大忙"
)
_HOSTILE_RE = re.compile(
    r"滚蛋|滚出去|闭嘴吧?垃圾|你个垃圾|傻逼|煞笔|沙比|弱智|蠢货|废物|去死|有病吧|智障|狗东西"
)
_BANTER_SHIELD_RE = re.compile(
    r"哈哈|hhh|开玩笑|逗你|狗头|🐶|jk|啦啦|笨蛋|小傻瓜|嘿嘿|嘻嘻|偷笑|doge",
    re.IGNORECASE,
)


def affection_stage(score: float) -> dict[str, Any]:
    val = max(AFFECTION_MIN, min(AFFECTION_MAX, float(score)))
    for st in AFFECTION_STAGES:
        if val <= st["max"]:
            return st
    return AFFECTION_STAGES[-1]


def _cn_day_key(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts + 8 * 3600))


class AffectionEngine:
    """Six-tier affection engine persisted in SQLite with relationship-aware damping."""

    def __init__(self, db_path: str, *, passive_cooldown_s: float = 300.0):
        self.db_path = db_path
        self.passive_cooldown_s = max(10.0, float(passive_cooldown_s))
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS affection (
                gid TEXT NOT NULL,
                uid TEXT NOT NULL,
                nickname TEXT NOT NULL DEFAULT '',
                score REAL NOT NULL DEFAULT 0.0,
                locked INTEGER NOT NULL DEFAULT 0,
                last_gain_ts REAL NOT NULL DEFAULT 0.0,
                neg_day TEXT NOT NULL DEFAULT '',
                neg_count INTEGER NOT NULL DEFAULT 0,
                neg_loss REAL NOT NULL DEFAULT 0.0,
                updated_ts REAL NOT NULL DEFAULT 0.0,
                PRIMARY KEY (gid, uid)
            );
            """
        )
        self._conn.commit()

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass

    def get(self, gid: str, uid: str) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT * FROM affection WHERE gid=? AND uid=?",
            (str(gid), str(uid)),
        ).fetchone()
        if row is None:
            st = affection_stage(0.0)
            return {
                "gid": str(gid), "uid": str(uid), "nickname": "",
                "score": 0.0, "locked": False, "stage": st,
            }
        score = float(row["score"])
        return {
            "gid": str(row["gid"]),
            "uid": str(row["uid"]),
            "nickname": str(row["nickname"] or ""),
            "score": round(score, 2),
            "locked": bool(row["locked"]),
            "last_gain_ts": float(row["last_gain_ts"]),
            "neg_day": str(row["neg_day"] or ""),
            "neg_count": int(row["neg_count"]),
            "neg_loss": float(row["neg_loss"]),
            "stage": affection_stage(score),
        }

    def set_score(self, gid: str, uid: str, score: float,
                  *, nickname: str = "", locked: bool | None = None) -> dict[str, Any]:
        cur = self.get(gid, uid)
        clamped = round(max(AFFECTION_MIN, min(AFFECTION_MAX, float(score))), 2)
        new_nick = _single_line(nickname, 32) or cur["nickname"]
        new_locked = cur["locked"] if locked is None else bool(locked)
        now = time.time()
        self._conn.execute(
            """
            INSERT INTO affection(gid, uid, nickname, score, locked, updated_ts)
            VALUES(?, ?, ?, ?, ?, ?)
            ON CONFLICT(gid, uid) DO UPDATE SET
                nickname=excluded.nickname,
                score=excluded.score,
                locked=excluded.locked,
                updated_ts=excluded.updated_ts
            """,
            (str(gid), str(uid), new_nick, clamped, 1 if new_locked else 0, now),
        )
        self._conn.commit()
        return self.get(gid, uid)

    def set_locked(self, gid: str, uid: str, locked: bool) -> dict[str, Any]:
        cur = self.get(gid, uid)
        return self.set_score(gid, uid, cur["score"], nickname=cur["nickname"], locked=locked)

    def apply_interaction(self, gid: str, uid: str, nickname: str, text: str,
                          *, mentioned: bool = False,
                          now: float | None = None) -> dict[str, Any]:
        """Apply 0-Token heuristic affection delta with dual anti-collapse damping."""
        cur_ts = time.time() if now is None else float(now)
        rec = self.get(gid, uid)
        nick = _single_line(nickname, 32) or rec["nickname"]
        score = float(rec["score"])
        if rec["locked"]:
            return {**rec, "delta": 0.0, "reason": "locked"}

        msg = str(text or "")
        day_key = _cn_day_key(cur_ts)
        neg_day = rec.get("neg_day", "")
        neg_count = int(rec.get("neg_count", 0)) if neg_day == day_key else 0
        neg_loss = float(rec.get("neg_loss", 0.0)) if neg_day == day_key else 0.0
        last_gain = float(rec.get("last_gain_ts", 0.0))

        delta = 0.0
        reason = "none"

        if _HOSTILE_RE.search(msg):
            # Friendly banter shield for familiar+ users
            if score >= 20.0 and _BANTER_SHIELD_RE.search(msg):
                delta = 0.0
                reason = "banter_shield"
            else:
                raw_loss = 3.0
                # High-affection damping
                if score >= 80.0:
                    raw_loss *= 0.30
                elif score >= 60.0:
                    raw_loss *= 0.45
                elif score >= 40.0:
                    raw_loss *= 0.60
                # Same-day spiral exponential decay
                raw_loss *= (0.70 ** neg_count)
                # Daily loss cap
                remain_cap = max(0.0, DAILY_LOSS_CAP - neg_loss)
                applied_loss = min(raw_loss, remain_cap)
                if applied_loss > 0.01:
                    delta = -round(applied_loss, 2)
                    neg_count += 1
                    neg_loss = round(neg_loss + applied_loss, 2)
                    neg_day = day_key
                    reason = "hostile_damped"
                else:
                    reason = "daily_loss_capped"
        elif _POSITIVE_RE.search(msg):
            if (cur_ts - last_gain) >= self.passive_cooldown_s or mentioned:
                delta = 1.5
                last_gain = cur_ts
                reason = "positive"
        elif mentioned and (cur_ts - last_gain) >= self.passive_cooldown_s:
            delta = 0.4
            last_gain = cur_ts
            reason = "passive_chat"

        new_score = round(max(AFFECTION_MIN, min(AFFECTION_MAX, score + delta)), 2)
        if delta != 0.0 or nick != rec["nickname"]:
            self._conn.execute(
                """
                INSERT INTO affection(
                    gid, uid, nickname, score, locked,
                    last_gain_ts, neg_day, neg_count, neg_loss, updated_ts
                ) VALUES(?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
                ON CONFLICT(gid, uid) DO UPDATE SET
                    nickname=excluded.nickname,
                    score=excluded.score,
                    last_gain_ts=excluded.last_gain_ts,
                    neg_day=excluded.neg_day,
                    neg_count=excluded.neg_count,
                    neg_loss=excluded.neg_loss,
                    updated_ts=excluded.updated_ts
                """,
                (str(gid), str(uid), nick, new_score, last_gain,
                 neg_day, neg_count, neg_loss, cur_ts),
            )
            self._conn.commit()
        updated = self.get(gid, uid)
        updated["delta"] = delta
        updated["reason"] = reason
        return updated

    def top_list(self, gid: str, limit: int = 8) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT uid, nickname, score, locked FROM affection "
            "WHERE gid=? ORDER BY score DESC LIMIT ?",
            (str(gid), max(1, int(limit))),
        ).fetchall()
        out = []
        for r in rows:
            sc = float(r["score"])
            out.append({
                "uid": str(r["uid"]),
                "nickname": str(r["nickname"] or r["uid"]),
                "score": round(sc, 1),
                "locked": bool(r["locked"]),
                "stage": affection_stage(sc),
            })
        return out

    def build_prompt_hint(self, gid: str, uid: str, nickname: str = "") -> str:
        rec = self.get(gid, uid)
        score = rec["score"]
        # Avoid injecting noise when score is strictly 0 (unseen stranger = normal default)
        if score == 0.0 and not rec["locked"]:
            return ""
        st = rec["stage"]
        who = _single_line(nickname or rec["nickname"] or uid, 24)
        return (
            f"【群友关系感知】当前说话的「{who}」与你的好感度为 {score:.0f}（{st['label']}）：{st['hint']}"
        )
