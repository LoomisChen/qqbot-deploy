"""Group-chat LLM bot for a OneBot v11 protocol endpoint (waylay / New QQbot).

Sees *every* group message, decides when to speak:
  * always answers when @-mentioned
  * otherwise joins in randomly with reply_prob, at most once every min_interval
  * private (C2C) messages are the OWNER's management channel (管理通道): a pure
    console — deterministic commands only, never in character, no LLM call.
    PRIVATE_MODE=chat restores the old "answer private messages in persona".

Per-group personas, layers (later wins):
  1. env defaults (BOT_NAME/SYSTEM_PROMPT/REPLY_PROB/MIN_INTERVAL)
  2. PERSONAS_FILE (/app/personas.json) — default + per-group
  3. runtime owner overrides (DATA_DIR/persona_overrides.json) — "default"
     bucket written by 管理通道, per-group buckets written by group commands

Runtime master switches (联网 / 看图) live in the same file under "runtime" and
beat every persona-level setting; 管理通道 can flip them without a restart.

Named persona library: every *.md under DATA_DIR/personas/ is a ready-made
character. The first "# name" line is its display name, the rest is the prompt.
Owner switches with "切换人格：<name>" (or "换人设：<name>"), and
"人格库" lists what is available. In a group the switch is stored per group; in
the management channel it becomes the DEFAULT persona (every group without its
own setting). Overrides survive restarts.

Owner: OWNER_QQ is a comma separated list of QQ numbers. Only those accounts can
change the persona; commands are parsed deterministically (not by the model).

Env:
  ONEBOT_WS / API_KEY / BASE_URL / MODEL
  BOT_NAME / SYSTEM_PROMPT / REPLY_PROB / MIN_INTERVAL / HISTORY_SIZE
  GROUP_WHITELIST / PERSONAS_FILE / DATA_DIR / PERSONA_DIR / OWNER_QQ
  PRIVATE_MODE (admin|chat) / ADMIN_REFUSE_TEXT / ADMIN_REFUSE_COOLDOWN
  AUTO_JOIN (owner|all|off) — 谁的加群邀请自动同意
  AGENT_URL / AGENT_ENABLED / AGENT_TIMEOUT — 云端 dsh-agent
  ENABLE_SEARCH / SEARCH_ON_AT / SEARCH_KEYWORDS
  ENABLE_VISION / VISION_MODEL / VISION_MAX_IMAGES / VISION_MAX_BYTES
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

# --- 私聊 = 管理通道（默认）。admin：纯控制台，不用人设回话；chat：旧行为 ---
PRIVATE_MODE = os.getenv("PRIVATE_MODE", "admin").strip().lower()
if PRIVATE_MODE not in ("admin", "chat"):
    PRIVATE_MODE = "admin"
ADMIN_REFUSE_TEXT = os.getenv(
    "ADMIN_REFUSE_TEXT", "这是主人的管理通道，我只在群里聊天。").strip()
ADMIN_REFUSE_COOLDOWN = float(os.getenv("ADMIN_REFUSE_COOLDOWN", "600"))

# --- 云端 agent（dsh headless，装在 dsh-agent 容器里，HTTP 唤起）---
AGENT_URL = os.getenv("AGENT_URL", "http://127.0.0.1:7788").rstrip("/")
AGENT_ENABLED = os.getenv("AGENT_ENABLED", "true").strip().lower() != "false" and bool(AGENT_URL)
AGENT_TIMEOUT = int(os.getenv("AGENT_TIMEOUT", "900"))
AGENT_SESSION_FILE = os.path.join(DATA_DIR, "agent_session.json")
AGENT_OUTBOX = os.path.join(DATA_DIR, "agent_outbox")
CURRENT_WS = None
LAST_RUN_ID = ""

# --- 加群邀请：谁发起的邀请可以自动同意 ---
AUTO_JOIN = os.getenv("AUTO_JOIN", "owner").strip().lower()   # owner | all | off
INVITES_FILE = os.path.join(DATA_DIR, "invites.json")

# --- vision: read the pictures people post in the group ---
ENABLE_VISION = os.getenv("ENABLE_VISION", "true").strip().lower() != "false"
VISION_MODEL = os.getenv("VISION_MODEL", "").strip() or MODEL
VISION_MAX_IMAGES = int(os.getenv("VISION_MAX_IMAGES", "1"))
VISION_MAX_BYTES = int(os.getenv("VISION_MAX_BYTES", str(6 * 1024 * 1024)))

START_TS = time.time()

llm = AsyncOpenAI(api_key=API_KEY or "sk-not-configured", base_url=BASE_URL)

SEARCH_HINT = ("（这次附带了实时搜索结果，务必以搜索结果为准；结果里没有的就说不清楚，"
               "不要凭印象编造天气、新闻、价格这类实时信息。）")

histories: dict[str, list[str]] = {}
last_spoke: dict[str, float] = {}
known_groups: dict[str, str] = {}            # gid -> 群名（主动向 OneBot 查到的真实群列表）
_last_group_refresh: float = 0.0
recent_replies: dict[str, list[str]] = {}   # 最近几条回复，用于压制口头禅密度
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
    "vision": None,           # None = follow the global ENABLE_VISION gate
    "model": None,            # None = 用全局 MODEL；可按群/私聊单独指定
    "reasoning_effort": None,  # None = 不传该参数；可选 low/medium/high/max
}

# --- owner commands (deterministic; anchored so casual chat never triggers them) ---
CMD_SET_PROMPT = re.compile(
    r"^\s*[/#]?\s*(?:改|换|设|设置|调整)?\s*"
    r"(?:人格|人设|性格|设定)\s*(?:改成|设为|变成|修改为|[:：]|　|\s)\s*(.+)$", re.S)
CMD_SET_NAME = re.compile(r"^\s*[/#]?\s*(?:改|换|设置)?\s*(?:名字|昵称|网名|名)\s*"
                          r"(?:改成|设为|叫|[:：]|　|\s)\s*(\S{1,20})\s*$")
CMD_SET_MODEL = re.compile(r"^\s*[/#]?\s*(?:模型|换模型|用模型|改模型)\s*"
                           r"(?:改成|设为|换成|为|[:：]|　|\s)\s*(\S{1,40})\s*$")
CMD_SET_EFFORT = re.compile(r"^\s*[/#]?\s*(?:思考|思考强度|思考等级|推理|推理强度)\s*"
                            r"(?:改成|设为|换成|为|[:：]|　|\s)\s*(\S{1,20})\s*$")
CMD_SHOW = re.compile(r"^\s*[/#]?\s*(?:你的人格|你的设定|当前人格|人格|人设)\s*[?？]?\s*$")
CMD_RESET = re.compile(r"^\s*[/#]?\s*(?:重置人格|重置人设|恢复默认|恢复原样|忘了吧|初始化)\s*$")
CMD_USE_PERSONA = re.compile(
    r"^\s*[/#]?\s*(?:切换|换|用|套用|使用)\s*(?:人格|人设)\s*"
    r"(?:成|为|到)?\s*(?:[:：]|　|\s)\s*(\S{1,30})\s*$")
CMD_LIST_PERSONAS = re.compile(
    r"^\s*[/#]?\s*(?:人格库|人设库|有哪些人设|有哪些人格|列一下人设|列出人设|人设列表)\s*[?？]?\s*$")
CMD_MUTE = re.compile(r"^\s*[/#]?\s*(?:闭嘴|别说话|安静点|少说话|不爱说话|别插话)\s*$")
CMD_ACTIVE = re.compile(r"^\s*[/#]?\s*(?:活跃点|多说点|话多点|积极点|多说说话)\s*$")
CMD_SET_ACTIVITY = re.compile(
    r"^\s*[/#]?\s*(?:活跃度|话痨度|回复率|活跃率)\s*"
    r"(?:(?:改成|设为|设置|调到|为|[:：]|　)\s*)?"
    r"(?P<value>\d{1,3}(?:\.\d+)?)\s*[%％]?\s*$")
CMD_RESET_ACTIVITY = re.compile(
    r"^\s*[/#]?\s*(?:活跃度|话痨度|回复率|活跃率)\s*(?:改成|设为|调成|回到)?\s*"
    r"(?:默认|原样|恢复默认)\s*$")
CMD_SHOW_ACTIVITY = re.compile(r"^\s*[/#]?\s*(?:活跃度|话痨度|回复率|活跃率)\s*[?？]?\s*$")
COMMAND_HINT = re.compile(r"人格|人设|性格|设定|改名|闭嘴|恢复默认|活跃点|活跃度|安静点|"
                          r"人格库|换人设|切换人格|模型|思考|联网|看图|重置")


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
    """Merge env defaults <- personas.json <- runtime overrides (管理通道 / 群指令).

    `group_id` "" means "the default scope": no group layer at all.
    """
    merged = dict(BASE_PERSONA)
    personas = load_personas()
    overrides = load_overrides()
    layers = [
        personas.get("default") or {},
        overrides.get("default") or {},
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


def _every_n(prob: float) -> str:
    """把插话概率翻成『每 N 条消息一次』这种更好懂的说法。"""
    return "∞" if prob <= 0 else str(max(1, round(1 / prob)))


async def fetch_group_list(timeout: float = 10.0) -> dict[str, str]:
    """另开一条 WS 向 OneBot 要真实群列表（不影响主连接）。"""
    groups: dict[str, str] = {}
    try:
        async with aiohttp.ClientSession() as sess:
            async with sess.ws_connect(WS_URL, timeout=timeout) as ws:
                echo = f"grouplist-{int(time.time() * 1000)}"
                await ws.send_str(json.dumps(
                    {"action": "get_group_list", "params": {}, "echo": echo}))
                while True:
                    msg = await asyncio.wait_for(ws.receive(), timeout=timeout)
                    if msg.type != aiohttp.WSMsgType.TEXT:
                        continue
                    data = json.loads(msg.data)
                    if data.get("echo") != echo:
                        continue
                    for g in data.get("data") or []:
                        gid = str(g.get("group_id") or "")
                        if gid:
                            groups[gid] = g.get("group_name") or ""
                    break
    except Exception as exc:
        print(f"[bot] group list refresh failed: {type(exc).__name__}: {exc}", flush=True)
    return groups


async def group_refresh_loop(interval: float = 600.0) -> None:
    """定期刷新群列表；重启后即使某个群没说话，状态里也能看到它。"""
    global _last_group_refresh
    while True:
        groups = await fetch_group_list()
        if groups:
            known_groups.clear()
            known_groups.update(groups)
            _last_group_refresh = time.time()
            names = "、".join(f"{n or '?'}({g})" for g, n in known_groups.items())
            print(f"[bot] 在 {len(groups)} 个群：{names}", flush=True)
        await asyncio.sleep(interval)


def _groups_line() -> str:
    """状态里那行群信息：优先用真实群列表，拿不到再退回『本次见过』。"""
    seen = sorted(k.split(":", 1)[1] for k in histories if k.startswith("group:"))
    if known_groups:
        items = "、".join(f"{name or '?'}({gid})" for gid, name in sorted(known_groups.items()))
        return f"在的群（{len(known_groups)}）：{items}"
    return f"本次见过的群：{'、'.join(seen) if seen else '（暂无）'}"


def describe_persona(p: dict) -> str:
    search = "跟随全局" if p["search"] is None else ("开" if p["search"] else "关")
    model = p.get("model") or f"{MODEL}（全局）"
    effort = p.get("reasoning_effort") or "默认"
    return (f"我现在叫「{p['name']}」，插话概率 {p['reply_prob']:.0%}，"
            f"同群冷却 {p['min_interval']:.0f} 秒，联网 {search}，"
            f"看图 {vision_label(p)}，模型 {model}，思考 {effort}。\n"
            f"设定：{p['prompt'][:120]}")


# ---------------------------------------------------------------------------
# 运行时总开关（管理通道可改，优先级高于人设里的 search / 看图开关）
# ---------------------------------------------------------------------------

def runtime_setting(name: str):
    """True/False when the management channel pinned this switch, else None."""
    value = (load_overrides().get("runtime") or {}).get(name)
    return value if isinstance(value, bool) else None


def search_enabled(persona: dict) -> bool:
    """管理通道「联网」总开关 > 人设 search > ENABLE_SEARCH。"""
    override = runtime_setting("search")
    if override is not None:
        return override
    if persona.get("search") is not None:
        return bool(persona["search"])
    return ENABLE_SEARCH


def vision_enabled(persona: dict | None = None) -> bool:
    """本群设定 > 管理通道总开关 > ENABLE_VISION。"""
    if persona is not None and persona.get("vision") is not None:
        return bool(persona["vision"])
    override = runtime_setting("vision")
    return ENABLE_VISION if override is None else override


def vision_label(persona: dict) -> str:
    if persona.get("vision") is not None:
        return "开" if persona["vision"] else "关"
    return "跟随全局" if runtime_setting("vision") is None else "跟随总开关"


def search_label(persona: dict) -> str:
    if runtime_setting("search") is not None:
        return "跟随总开关"
    if persona.get("search") is None:
        return "跟随全局"
    return "开" if persona["search"] else "关"


def set_override(bucket: str, key: str | None, patch: dict) -> None:
    """Write one layer of persona_overrides.json.

    bucket: "default" | "group" | "runtime" (key = group id for "group").
    A None value deletes that field, and an empty layer is dropped, so the file
    only ever holds real overrides.
    """
    data = dict(load_overrides())
    groups = {k: dict(v) for k, v in (data.get("groups") or {}).items()}
    if bucket == "group":
        target = dict(groups.get(key or "") or {})
    else:
        target = dict(data.get(bucket) or {})
    for name, value in patch.items():
        if value is None:
            target.pop(name, None)
        else:
            target[name] = value
    if bucket == "group":
        if target:
            groups[key or ""] = target
        else:
            groups.pop(key or "", None)
        data["groups"] = groups
    elif target:
        data[bucket] = target
    else:
        data.pop(bucket, None)
    save_overrides(data)


def clear_override(bucket: str, key: str | None = None) -> None:
    data = dict(load_overrides())
    if bucket == "group":
        groups = {k: dict(v) for k, v in (data.get("groups") or {}).items()}
        groups.pop(key or "", None)
        data["groups"] = groups
    else:
        data.pop(bucket, None)
    save_overrides(data)


# ---------------------------------------------------------------------------
# 管理通道：私聊里的确定性控制台（不经过模型，不按人设说话）
# ---------------------------------------------------------------------------

ADMIN_HELP = """🛠 千问 · 管理通道
私聊只做管理，不扮演角色；群里照常按人设聊天。

状态 ｜ 帮助
人格 / 人格：<描述> / 重置
改名：<名字>
活跃点 / 闭嘴 / 活跃度 30% / 活跃度 默认
联网 开|关|跟随 ｜ 看图 开|关|跟随
人格库 ｜ 切换人格：<名字>
群列表 ｜ 群 <群号>
群 <群号> 人格：<描述> ｜ 改名：<名字> ｜ 切换人格：<名字>
群 <群号> 闭嘴 ｜ 活跃点 ｜ 联网 开|关 ｜ 重置

云端 agent
跑 <任务> ｜ 继续 <补充> ｜ 任务 ｜ 结果 [编号] ｜ 停 [编号]

加群
邀请列表 ｜ 同意 [群号] ｜ 拒绝 [群号] ｜ 加群 <群号>
（大号把「邀请你加入群聊」卡片发给我 → 我直接加；别人邀请会先问你）

群里
@我 发指令 → 只改当前群（@我 发「帮助」看群指令表）

「重置」= 清掉默认覆盖，回到 personas.json 的设定。"""

# 群里 @ 我时用的指令：默认只改「当前这个群」
GROUP_HELP = """🛠 群设置（主人 @ 我 就能改，默认只改本群）
状态 ｜ 帮助
人格 / 人格：<描述> / 重置
改名：<名字>
活跃点 / 闭嘴 / 活跃度 30% / 活跃度 默认
联网 开|关|跟随 ｜ 看图 开|关|跟随
模型：<名字> / 模型：默认 ｜ 思考：low|medium|high|max|默认
人格库 ｜ 切换人格：<名字>

跨群 / 全局
群列表 ｜ 群 <群号>（看那个群）｜ 群 <群号> 人格：<描述> / 闭嘴 / 联网 关 / 重置

云端 agent（私聊里用）
跑 <任务> ｜ 继续 ｜ 任务 ｜ 结果 ｜ 停

「重置」= 清掉本群的覆盖，回到默认人设。"""

GROUP_HELP_HINT = "主人 @ 我 发「帮助」能看全部指令。"

ADMIN_STATUS = re.compile(r"^\s*(?:状态|情况|status|/status)\s*$", re.I)
ADMIN_HELP_RE = re.compile(r"^\s*(?:帮助|指令|help|\?|？|/help|/h)\s*$", re.I)
ADMIN_GROUPS = re.compile(r"^\s*(?:群列表|有哪些群|/groups)\s*$", re.I)
ADMIN_GROUP = re.compile(r"^\s*群\s*(\d{5,12})\s*(.*)$", re.S)
ADMIN_RESET = re.compile(r"^\s*(?:重置|恢复默认|取消覆盖|初始化)\s*$")
ADMIN_SWITCH = re.compile(
    r"^\s*(?:切换|换|用|套用|使用)\s*(?:人格|人设)\s*(?:成|为|到)?\s*"
    r"(?:[:：]|　|\s)\s*(\S{1,30})\s*$")
ADMIN_LIB = re.compile(
    r"^\s*(?:人格库|人设库|有哪些人设|有哪些人格|人设列表|/lib)\s*[?？]?\s*$", re.I)
ADMIN_SEARCH = re.compile(
    r"^\s*(?:联网|搜索|search)\s*[:：]?\s*(开|关|on|off|跟随|自动|auto|true|false)\s*$",
    re.I)
ADMIN_VISION = re.compile(
    r"^\s*(?:看图|识图|vision)\s*[:：]?\s*(开|关|on|off|跟随|自动|auto|true|false)\s*$",
    re.I)

# 云端 agent：跑任务 / 继续 / 列表 / 结果 / 停
ADMIN_RUN = re.compile(r"^\s*(?:/跑|跑|执行|干|agent)\s*[:：]?\s+(\S.*)$", re.S)
ADMIN_CONTINUE = re.compile(r"^\s*(?:继续|接着|续|/继续)\s*[:：]?\s+(\S.*)$", re.S)
ADMIN_TASKS = re.compile(r"^\s*(?:任务|任务列表|/tasks|/task)\s*[?？]?\s*$", re.I)
ADMIN_RESULT = re.compile(r"^\s*(?:结果|看结果|进度|/result)\s*[:：]?\s*(\S*)\s*$", re.I)
ADMIN_AGENT_STOP = re.compile(r"^\s*(?:停|停止|中止|/stop)\s*[:：]?\s*(\S*)\s*$", re.I)

_refused_at: dict[str, float] = {}


def _onoff(flag: bool) -> str:
    return "开" if flag else "关"


def _flag_of(word: str):
    """True / False / None(=跟随) from a switch word."""
    value = word.strip().lower()
    if value in ("开", "on", "true", "1", "启用"):
        return True
    if value in ("关", "off", "false", "0", "关闭"):
        return False
    return None


def _uptime() -> str:
    total = int(time.time() - START_TS)
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours} 小时 {minutes} 分"
    if minutes:
        return f"{minutes} 分 {seconds} 秒"
    return f"{seconds} 秒"


def admin_status() -> str:
    base = persona_for("")
    seen = sorted(k.split(":", 1)[1] for k in histories if k.startswith("group:"))
    overrides = load_overrides()
    default_ov = overrides.get("default") or {}
    group_ov = overrides.get("groups") or {}
    runtime = overrides.get("runtime") or {}
    library = load_persona_library()

    net = _onoff(search_enabled(base))
    if runtime.get("search") is not None:
        net += "（总开关）"
    eye = _onoff(vision_enabled())
    if runtime.get("vision") is not None:
        eye += "（总开关）"
    return "\n".join([
        "🛠 千问 · 管理通道",
        f"模型 {MODEL}（默认）｜ 联网 {net} ｜ 看图 {eye}",
        f"主人 {','.join(sorted(OWNER_QQ)) or '（未设置）'} ｜ 已运行 {_uptime()}",
        f"云端 agent：{AGENT_URL if AGENT_ENABLED else '未启用'}"
        + (f"（上次 #{_agent_memory().get('last_run')}）" if _agent_memory().get("last_run") else ""),
        "",
        f"默认人设：{base['name']} ｜ 插话 {base['reply_prob']:.0%} ｜ "
        f"冷却 {base['min_interval']:.0f}s ｜ 联网 {search_label(base)}",
        f"默认覆盖：{'有' if default_ov else '无'} ｜ 群覆盖：{len(group_ov)} 个",
        f"人格库：{'、'.join(library) if library else '（空）'}",
        _groups_line(),
    ])


def admin_group_status(gid: str) -> str:
    p = persona_for(gid)
    pinned = (load_personas().get("groups") or {}).get(gid) or {}
    runtime_ov = (load_overrides().get("groups") or {}).get(gid) or {}
    library = load_persona_library()
    source = ("人格库「" + p["name"] + "」") if p["name"] in library else "自定义 / 默认"
    return "\n".join([
        f"群 {gid}",
        f"名字 {p['name']} ｜ 插话 {p['reply_prob']:.0%} ｜ "
        f"冷却 {p['min_interval']:.0f}s ｜ 联网 {search_label(p)} ｜ 看图 {vision_label(p)}",
        f"来源 {source} ｜ personas.json {'有' if pinned else '无'} ｜ "
        f"运行期覆盖 {'有' if runtime_ov else '无'}",
        f"设定：{p['prompt'][:120]}{'…' if len(p['prompt']) > 120 else ''}",
    ])


def admin_switch_persona(scope: str, wanted: str) -> str:
    """Switch to a persona from the library. scope "" = the DEFAULT persona."""
    library = load_persona_library()
    where = "默认" if not scope else f"群 {scope}"
    target = "default" if not scope else "group"
    wanted = wanted.strip(" ：:，,。")

    name = match_library_name(library, wanted)
    if name:
        prompt = library[name]
        set_override(target, scope or None, {"name": name, "prompt": prompt})
        print(f"[bot] admin switched persona for {scope or 'default'}: "
              f"{name} ({len(prompt)} chars)", flush=True)
        tail = "对没有单独设定的群生效" if not scope else "只在这个群生效"
        return f"{where}人设已切到「{name}」（{len(prompt)} 字）\n{tail}"

    if wanted in ("默认", "默认人格", "恢复默认", "default", "千问"):
        set_override(target, scope or None, {"name": None, "prompt": None})
        base = persona_for(scope)
        return f"{where}已回到 personas.json 的「{base['name']}」。"

    # 长文本更可能是「直接给一段人设」，别当成拼错的人格名
    if len(wanted) >= 6:
        set_override(target, scope or None, {"prompt": wanted})
        print(f"[bot] admin set persona description for {scope or 'default'}: "
              f"{wanted[:60]}", flush=True)
        return (f"{where}人设已按这句描述更新：{wanted[:60]}"
                f"{'…' if len(wanted) > 60 else ''}")

    return f"人格库里没有「{wanted}」。现有：{'、'.join(library) or '（空）'}"


def admin_group_command(gid: str, rest: str) -> str:
    """「群 <号> …」：把同一套配置指令套到别的群。"""
    if not rest:
        return admin_group_status(gid)
    reply = handle_owner_command(gid, rest)
    if reply is not None:
        return reply
    if ADMIN_RESET.match(rest) or CMD_RESET.match(rest):
        clear_override("group", gid)
        return "覆盖已清掉。\n" + admin_group_status(gid)
    if CMD_SHOW.match(rest):
        return admin_group_status(gid)
    return ("这条群指令没看懂。可用：人格：<描述> / 改名：<名字> / 活跃度 30% / "
            "联网 开|关 / 看图 开|关 / 模型：<名字> / 切换人格：<名字> / 重置")


def handle_admin_command(text: str) -> str:
    """Everything the management channel understands. Always returns a reply."""
    text = (text or "").strip()
    if not text:
        return ADMIN_HELP

    if ADMIN_HELP_RE.match(text):
        return ADMIN_HELP
    if ADMIN_STATUS.match(text):
        return admin_status()
    if ADMIN_GROUPS.match(text):
        seen = sorted(k.split(":", 1)[1] for k in histories if k.startswith("group:"))
        pinned = sorted((load_personas().get("groups") or {}).keys())
        group_ov = sorted((load_overrides().get("groups") or {}).keys())
        lines = []
        if known_groups:
            lines.append(f"在的群（{len(known_groups)}）：")
            for gid, name in sorted(known_groups.items()):
                mark = "  ← 本次说过话" if gid in seen else ""
                lines.append(f"  {name or '?'} ({gid}){mark}")
        else:
            lines.append(f"本次见过的群：{'、'.join(seen) if seen else '（暂无，等刷新）'}")
        lines += [
            f"personas.json 单独设定：{'、'.join(pinned) if pinned else '（无）'}",
            f"运行期覆盖：{'、'.join(group_ov) if group_ov else '（无）'}",
            "看单个群：群 <群号>",
        ]
        return "\n".join(lines)

    m = ADMIN_GROUP.match(text)
    if m:
        return admin_group_command(m.group(1), m.group(2).strip())

    # 云端 agent：需要网络的动作用 AgentAction 交给异步层
    m = ADMIN_RUN.match(text)
    if m:
        return AgentAction("run", m.group(1))
    m = ADMIN_CONTINUE.match(text)
    if m:
        return AgentAction("continue", m.group(1))
    if ADMIN_TASKS.match(text):
        return AgentAction("list")
    m = ADMIN_RESULT.match(text)
    if m:
        return AgentAction("result", m.group(1))
    m = ADMIN_AGENT_STOP.match(text)
    if m:
        return AgentAction("stop", m.group(1))

    # 加群邀请
    if ADMIN_INVITES.match(text):
        return AgentAction("invites")
    m = ADMIN_JOIN.match(text)
    if m:
        return AgentAction("join", m.group(1) or "")
    m = ADMIN_ACCEPT.match(text)
    if m:
        return AgentAction("accept", m.group(1) or "")
    m = ADMIN_REJECT.match(text)
    if m:
        return AgentAction("reject", m.group(1) or "")

    m = ADMIN_SWITCH.match(text)
    if m:
        return admin_switch_persona("", m.group(1))

    if ADMIN_LIB.match(text):
        library = load_persona_library()
        if not library:
            return "人格库是空的。把 .md 丢进 data/personas/ 就会自动出现。"
        base = persona_for("")
        return (f"人格库：{'、'.join(library)}\n"
                f"默认现在是「{base['name']}」，说「切换人格：名字」换。")

    m = ADMIN_SEARCH.match(text)
    if m:
        flag = _flag_of(m.group(1))
        set_override("runtime", None, {"search": flag})
        now = search_enabled(persona_for(""))
        extra = "" if flag is not None else "（回到人设设定）"
        return f"联网总开关：{_onoff(now)}{extra}"

    m = ADMIN_VISION.match(text)
    if m:
        flag = _flag_of(m.group(1))
        set_override("runtime", None, {"vision": flag})
        extra = "" if flag is not None else "（回到环境变量）"
        return f"看图总开关：{_onoff(vision_enabled())}{extra}"

    if ADMIN_RESET.match(text) or CMD_RESET.match(text):
        clear_override("default")
        base = persona_for("")
        return f"默认覆盖已清掉，回到 personas.json：「{base['name']}」。"

    m = CMD_SET_PROMPT.match(text)
    if m:
        prompt = m.group(1).strip(" ：:，,")
        if len(prompt) < 4:
            return "人格设定太短了，多说点细节我才好演。"
        set_override("default", None, {"prompt": prompt})
        print(f"[bot] admin set default persona: {prompt[:60]}", flush=True)
        return (f"默认人设已更新：{prompt[:80]}{'…' if len(prompt) > 80 else ''}\n"
                "（对没有单独设定的群生效）")

    m = CMD_SET_NAME.match(text)
    if m:
        name = m.group(1).strip()
        set_override("default", None, {"name": name})
        return f"默认名字改成「{name}」了。"

    if CMD_MUTE.match(text):
        set_override("default", None, {"reply_prob": 0.0})
        return "默认：不主动插话了，@ 才回。"

    if CMD_ACTIVE.match(text):
        set_override("default", None, {"reply_prob": 0.35, "min_interval": 12})
        return "默认：插话概率 35%，冷却 12 秒。"

    if CMD_SHOW.match(text):
        return "默认人设：\n" + describe_persona(persona_for(""))

    return "这条我没看懂。发「帮助」看全部指令。"


def _chunks(text: str, limit: int) -> list[str]:
    """Split a console reply so each QQ message stays under the gateway limit."""
    out: list[str] = []
    current = ""
    for line in text.splitlines(True):
        while len(line) > limit:
            if current:
                out.append(current)
                current = ""
            out.append(line[:limit])
            line = line[limit:]
        if len(current) + len(line) > limit:
            out.append(current)
            current = line
        else:
            current += line
    if current:
        out.append(current)
    return out or [""]


async def send_private(ws, uid: str, text: str) -> None:
    for chunk in _chunks(text, 1500):
        await send(ws, "send_private_msg", {
            "user_id": int(uid),
            "message": [{"type": "text", "data": {"text": chunk}}],
        })


async def send_group_text(ws, gid: str, text: str) -> None:
    """群里的回复也按长度切片，太长的配置说明不会发不出去。"""
    for chunk in _chunks(text, 1500):
        await send(ws, "send_group_msg", {
            "group_id": int(gid),
            "message": [{"type": "text", "data": {"text": chunk}}],
        })


async def handle_admin_private(ws, uid: str, text: str, images: list[str]) -> None:
    """The management channel: owner = console, anyone else = one polite no."""
    key = f"private:{uid}"
    print(f"[bot] <- {key} [admin] {text[:80] or '[图片]'}", flush=True)

    if not is_owner(uid):
        now = time.time()
        if now - _refused_at.get(uid, 0.0) >= ADMIN_REFUSE_COOLDOWN:
            _refused_at[uid] = now
            await send_private(ws, uid, ADMIN_REFUSE_TEXT)
            print(f"[bot] -> {key} [refused]: not owner", flush=True)
        return

    if not text:
        await send_private(ws, uid, "管理通道只认文字指令，图片我不看。发「帮助」看指令表。")
        return

    reply = handle_admin_command(text)
    if isinstance(reply, AgentAction):
        if reply.kind in ("accept", "reject", "invites", "join"):
            await run_invite_action(ws, uid, reply)
        else:
            await run_agent_action(ws, uid, reply)
        print(f"[bot] -> {key} [{reply.kind}] {reply.arg[:60]}", flush=True)
        return
    await send_private(ws, uid, reply)
    print(f"[bot] -> {key} [admin]: {reply[:100]}", flush=True)


# ---------------------------------------------------------------------------
# 云端 agent：dsh-agent 容器（dsh headless + HTTP /run）
# ---------------------------------------------------------------------------

class AgentAction:
    """管理通道里需要网络才能执行的动作，交给异步层去做。"""

    def __init__(self, kind: str, arg: str = ""):
        self.kind = kind
        self.arg = arg

    def __repr__(self) -> str:
        return f"AgentAction({self.kind!r}, {self.arg!r})"


AGENT_ICON = {"running": "🏃", "queued": "⏳", "done": "✅",
              "failed": "❌", "stopped": "⏹", "timeout": "⌛"}


async def _agent_call(method: str, path: str, payload=None, timeout: float = 6.0):
    if not AGENT_ENABLED:
        return None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as sess:
            async with sess.request(method, AGENT_URL + path, json=payload) as resp:
                if resp.status >= 400:
                    print(f"[bot] agent http {resp.status}: {(await resp.text())[:200]}",
                          flush=True)
                    return None
                return await resp.json()
    except Exception as exc:
        print(f"[bot] agent call failed: {type(exc).__name__}: {exc}", flush=True)
        return None


def _agent_memory() -> dict:
    try:
        with open(AGENT_SESSION_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _agent_remember(**kw) -> None:
    data = _agent_memory()
    data.update({k: v for k, v in kw.items() if v})
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = AGENT_SESSION_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, AGENT_SESSION_FILE)
    except Exception as exc:
        print(f"[bot] agent memory write failed: {exc}", flush=True)


async def outbox_put(uid: str, text: str) -> None:
    """Park a finished result on disk so a bot restart never loses it."""
    try:
        os.makedirs(AGENT_OUTBOX, exist_ok=True)
        path = os.path.join(AGENT_OUTBOX, f"{time.time():.0f}-{random.randint(1000, 9999)}.json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"uid": uid, "text": text}, fh, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception as exc:
        print(f"[bot] outbox write failed: {exc}", flush=True)


async def flush_outbox(ws=None) -> None:
    ws = ws or CURRENT_WS
    if ws is None:
        return
    try:
        names = sorted(os.listdir(AGENT_OUTBOX))
    except OSError:
        return
    for name in names:
        path = os.path.join(AGENT_OUTBOX, name)
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            os.replace(path, path + ".bad")
            continue
        try:
            await send_private(ws, str(data.get("uid", "")), str(data.get("text", "")))
        except Exception as exc:
            print(f"[bot] outbox send failed: {type(exc).__name__}: {exc}", flush=True)
            return
        os.remove(path)


def format_agent_result(d: dict) -> str:
    status = str(d.get("status") or "?")
    head = {"done": "✅ 跑完了", "failed": "❌ 跑挂了", "timeout": "⌛ 超时了",
            "stopped": "⏹ 已停"}.get(status, status)
    lines = [f"{head} #{d.get('id')}（{d.get('steps', 0)} 步）"]
    text = (d.get("text") or "").strip()
    if text:
        lines.append(text)
    err = (d.get("error") or "").strip()
    if err:
        lines.append(f"错误：{err[:400]}")
    if status == "failed" and not text and not err:
        lines.append("模型/工具没给出结果，发「结果 " + str(d.get("id")) + "」看细节。")
    return "\n".join(lines)


def format_agent_list(runs: list) -> str:
    if not runs:
        return "还没有任务。发「跑 <任务>」给我，我在云上开一个。"
    lines = ["最近任务："]
    for r in runs[:8]:
        icon = AGENT_ICON.get(str(r.get("status")), "•")
        lines.append(f"{icon} {r.get('id')} {str(r.get('task') or '')[:42]}"
                     f"（{r.get('steps', 0)} 步）")
    lines.append("详情：结果 <编号> ｜ 中止：停 <编号> ｜ 接着聊：继续 <补充>")
    return "\n".join(lines)


async def watch_agent_run(uid: str, run_id: str) -> None:
    deadline = time.time() + AGENT_TIMEOUT + 180
    while time.time() < deadline:
        await asyncio.sleep(4)
        d = await _agent_call("GET", f"/run/{run_id}", timeout=8)
        if not d:
            continue
        if d.get("status") in ("done", "failed", "stopped", "timeout"):
            if d.get("sessionId"):
                _agent_remember(session=d["sessionId"])
            await outbox_put(uid, format_agent_result(d))
            await flush_outbox()
            print(f"[bot] agent run {run_id} {d.get('status')} "
                  f"({d.get('steps', 0)} steps)", flush=True)
            return
    await outbox_put(uid, f"⌛ #{run_id} 太久没动静，我先不等了。发「结果 {run_id}」看它最后到哪一步。")


async def run_agent_action(ws, uid: str, action: AgentAction) -> None:
    if not AGENT_ENABLED:
        await send_private(ws, uid, "云端 agent 没开（AGENT_ENABLED=false）。")
        return

    if action.kind in ("run", "continue"):
        task = action.arg.strip()
        if len(task) < 2:
            await send_private(ws, uid, "任务太短了。用法：跑 看一下 qqbot-group 最近的日志")
            return
        session = _agent_memory().get("session") if action.kind == "continue" else None
        if action.kind == "continue" and not session:
            await send_private(ws, uid, "还没有能接着聊的会话，先用「跑 <任务>」开一个。")
            return
        data = await _agent_call("POST", "/run",
                                 {"task": task, "sessionId": session,
                                  "timeoutMs": AGENT_TIMEOUT * 1000},
                                 timeout=12)
        if not data or not data.get("id"):
            await send_private(ws, uid, "云端 agent 没响应（可能刚重启）。过几秒再发一次，"
                                        "或用「任务」看它活着没有。")
            return
        global LAST_RUN_ID
        LAST_RUN_ID = str(data["id"])
        _agent_remember(last_run=LAST_RUN_ID)
        asyncio.create_task(watch_agent_run(uid, LAST_RUN_ID))
        tail = "（接着上一个会话）" if session else ""
        await send_private(ws, uid, f"🤖 开跑 #{LAST_RUN_ID}{tail}\n{task[:120]}\n"
                                    "跑完我把结果发你；「任务」看状态，「停 " + LAST_RUN_ID + "」中止。")
        return

    if action.kind == "list":
        data = await _agent_call("GET", "/runs?limit=8", timeout=6)
        if not data:
            await send_private(ws, uid, "读不到云端 agent 的任务列表（它可能离线了）。")
            return
        await send_private(ws, uid, format_agent_list(data.get("runs") or []))
        return

    rid = action.arg.strip() or LAST_RUN_ID or _agent_memory().get("last_run", "")
    if not rid:
        await send_private(ws, uid, "还没跑过任务。用法：跑 <任务>")
        return

    if action.kind == "result":
        d = await _agent_call("GET", f"/run/{rid}", timeout=8)
        if not d:
            await send_private(ws, uid, f"找不到任务 {rid}（或 agent 离线）。")
            return
        if d.get("status") in ("queued", "running"):
            await send_private(ws, uid, f"🏃 #{rid} 还在跑（{d.get('steps', 0)} 步）"
                                        f"{chr(10) + d.get('lastAction', '') if d.get('lastAction') else ''}")
            return
        await send_private(ws, uid, format_agent_result(d))
        return

    if action.kind == "stop":
        d = await _agent_call("POST", f"/run/{rid}/stop", {}, timeout=8)
        if not d:
            await send_private(ws, uid, f"停不了 {rid}（或 agent 离线）。")
            return
        await send_private(ws, uid, f"⏹ 让 #{rid} 停了。" if d.get("stopped")
                           else f"#{rid} 已经结束了，没在跑。")
        return


# ---------------------------------------------------------------------------
# 加群邀请：waylay 把 NTQQ 的群通知翻成 OneBot request 事件
#   {"post_type":"request","request_type":"group","sub_type":"invite",
#    "group_id":…, "user_id":邀请人, "flag":"seq|groupCode|type"}
# 同意 = set_group_add_request(flag, approve=true)
# ---------------------------------------------------------------------------

ADMIN_INVITES = re.compile(r"^\s*(?:邀请列表|群邀请|邀请|待处理邀请|/invites)\s*[?？]?\s*$", re.I)
ADMIN_ACCEPT = re.compile(r"^\s*(?:同意|接受|通过|/accept)\s*[:：]?\s*(\d{5,12})?\s*$", re.I)
ADMIN_REJECT = re.compile(r"^\s*(?:拒绝|不同意|/reject)\s*[:：]?\s*(\d{5,12})?\s*$", re.I)
ADMIN_JOIN = re.compile(r"^\s*(?:加群|进群|加入群|/join)\s*[:：]?\s*(\d{5,12})?\s*$", re.I)

_pending_rpc: dict[str, asyncio.Future] = {}


async def rpc(ws, action: str, params: dict, timeout: float = 15.0):
    """Send an OneBot action and wait for its echo response (None on timeout)."""
    echo = f"rpc-{time.time():.3f}-{random.randint(1000, 9999)}"
    loop = asyncio.get_running_loop()
    fut = loop.create_future()
    _pending_rpc[echo] = fut
    try:
        await ws.send_str(json.dumps(
            {"action": action, "params": params, "echo": echo}, ensure_ascii=False))
        return await asyncio.wait_for(fut, timeout)
    except Exception as exc:
        print(f"[bot] rpc {action} failed: {type(exc).__name__}: {exc}", flush=True)
        return None
    finally:
        _pending_rpc.pop(echo, None)


def extract_invite_card(message) -> str:
    """Pull the group code out of a QQ '邀请你加入群聊' JSON card."""
    for seg in message or []:
        if not isinstance(seg, dict) or seg.get("type") != "json":
            continue
        raw = (seg.get("data") or {}).get("data")
        if not isinstance(raw, str):
            continue
        if "invite_join" not in raw and "qun.invite" not in raw:
            continue
        m = re.search(r"groupcode=(\d{5,12})", raw) \
            or re.search(r'"groupcode"\s*:\s*"?(\d{5,12})', raw) \
            or re.search(r'groupcode\\?"\s*:\s*\\?"?(\d{5,12})', raw)
        if m:
            print(f"[bot] invite card -> group {m.group(1)}", flush=True)
            return m.group(1)
        print(f"[bot] invite card without groupcode: {raw[:200]}", flush=True)
    return ""


def join_result_text(group_code: str, resp) -> str:
    """Turn the kernel's joinGroup reply into something a phone can read."""
    data = (resp or {}).get("data") or {}
    if (resp or {}).get("retcode") not in (0, None):
        return f"❌ 加群失败：{(resp or {}).get('msg') or '未知错误'}"
    result = data.get("result") if isinstance(data, dict) else None
    code = None
    verify = {}
    if isinstance(result, dict):
        code = result.get("result")
        verify = result.get("verifyInfo") or {}
    if code == 0:
        return f"✅ 已加入群 {group_code}。"
    if code == 1:
        return (f"📨 已提交加入「{group_code}」的申请，等群管理同意（这个群需要审批）。\n"
                f"进了群我就按人设聊天。")
    if verify.get("url"):
        return f"🔐 群 {group_code} 需要验证，去这个地址处理：{verify['url']}"
    return f"⚠️ 加群结果：{json.dumps(result, ensure_ascii=False)[:200]}"


async def kernel_join(ws, group_code: str) -> str:
    """Ask NTQQ to join a group (the waylay patch exposes __call)."""
    resp = await rpc(ws, "__call", {
        "service": "GroupService",
        "method": "joinGroup",
        "args": [{"groupCode": str(group_code)}],
    }, timeout=20)
    print(f"[bot] joinGroup {group_code} -> {json.dumps(resp, ensure_ascii=False)[:300] if resp else 'no reply'}",
          flush=True)
    return join_result_text(group_code, resp)


async def handle_invite_card(ws, uid: str, group_code: str) -> None:
    text = await kernel_join(ws, group_code)
    await send_private(ws, uid, text)


def load_invites() -> dict:
    try:
        with open(INVITES_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_invites(data: dict) -> None:
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = INVITES_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, INVITES_FILE)
    except Exception as exc:
        print(f"[bot] invites write failed: {exc}", flush=True)


def remember_invite(group_id: str, item: dict) -> None:
    data = load_invites()
    data[group_id] = item
    _write_invites(data)


def drop_invite(group_id: str) -> None:
    data = load_invites()
    if data.pop(group_id, None) is not None:
        _write_invites(data)


def owner_id() -> str:
    return sorted(OWNER_QQ)[0] if OWNER_QQ else ""


async def notify_owner(text: str) -> None:
    uid = owner_id()
    if not uid:
        return
    await outbox_put(uid, text)
    await flush_outbox()


async def approve_invite(ws, group_id: str, approve: bool = True) -> bool:
    item = load_invites().get(str(group_id))
    if not item or not item.get("flag"):
        return False
    await send(ws, "set_group_add_request", {
        "flag": item["flag"],
        "sub_type": item.get("sub") or "invite",
        "approve": bool(approve),
    })
    drop_invite(str(group_id))
    print(f"[bot] invite {group_id} {'approved' if approve else 'rejected'} "
          f"(inviter {item.get('inviter')}, flag {item.get('flag')})", flush=True)
    return True


async def handle_request(ws, event: dict) -> None:
    """加群邀请 / 入群申请 / 好友申请。"""
    rtype = str(event.get("request_type") or "")
    sub = str(event.get("sub_type") or "")
    group_id = str(event.get("group_id") or "")
    uid = str(event.get("user_id") or "")
    flag = str(event.get("flag") or "")
    comment = str(event.get("comment") or "")

    if rtype == "group" and sub in ("invite", "add") and group_id and flag:
        remember_invite(group_id, {
            "flag": flag, "sub": sub, "inviter": uid,
            "comment": comment[:120], "at": int(time.time()),
        })
        what = "入群申请" if sub == "add" else "加群邀请"
        if AUTO_JOIN == "all" or (AUTO_JOIN == "owner" and is_owner(uid)):
            text = await kernel_join(ws, group_id)
            drop_invite(group_id)
            await notify_owner(f"{text}\n（{what}，来自 {uid}）")
            print(f"[bot] auto-join {sub} group {group_id} by {uid}", flush=True)
        else:
            what2 = "申请进群" if sub == "add" else "邀我进群"
            await notify_owner(f"📨 有人{what2}：群 {group_id}（{uid} {comment[:40]}）\n"
                               f"回「加群 {group_id}」我就去，「拒绝 {group_id}」拒绝。")
            print(f"[bot] pending {sub} for group {group_id} by {uid}", flush=True)
        return

    if rtype == "friend":
        print(f"[bot] friend request from {uid} ({comment[:40]})", flush=True)
        if is_owner(uid):
            await send(ws, "set_friend_add_request", {"flag": flag, "approve": True})
            await notify_owner(f"✅ 已同意好友申请：{uid}")


async def run_invite_action(ws, uid: str, action) -> None:
    invites = load_invites()
    if action.kind == "invites":
        if not invites:
            await send_private(ws, uid, "没有待处理的加群邀请。")
            return
        lines = ["待处理的加群邀请："]
        for gid, item in invites.items():
            kind = "入群申请" if item.get("sub") == "add" else "邀请"
            lines.append(f"• 群 {gid}（{kind}，邀请人 {item.get('inviter')}）")
        lines.append("加群：加群 <群号> ｜ 拒绝：拒绝 <群号>")
        await send_private(ws, uid, "\n".join(lines))
        return

    if action.kind == "join":
        gid = action.arg or next(iter(invites), "")
        if not gid:
            await send_private(ws, uid, "要加哪个群？用法：加群 <群号>")
            return
        text = await kernel_join(ws, gid)
        if "❌" in text:                       # 内核这条路不行时退回老接口
            await approve_invite(ws, gid, True)
            text += "\n（已改走旧的 set_group_add_request，可能无效）"
        drop_invite(gid)
        await send_private(ws, uid, text)
        return

    approve = action.kind == "accept"
    targets = [action.arg] if action.arg else list(invites)
    if not targets:
        await send_private(ws, uid, "没有待处理的邀请。对方在群里/私聊邀请我之后我再同意。")
        return

    done, missing = [], []
    for gid in targets:
        ok = await approve_invite(ws, gid, approve)
        (done if ok else missing).append(gid)
    parts = []
    if done:
        parts.append(("✅ 已同意：" if approve else "⛔ 已拒绝：") + "、".join(done))
    if missing:
        parts.append("没有这个群的待处理邀请：" + "、".join(missing))
    await send_private(ws, uid, "\n".join(parts))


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

    # 「群 <号> …」= 把配置套到别的群
    m = ADMIN_GROUP.match(text)
    if m:
        return admin_group_command(m.group(1), m.group(2).strip())

    if ADMIN_STATUS.match(text):
        return describe_persona(current)

    if ADMIN_GROUPS.match(text):
        pinned = sorted((load_personas().get("groups") or {}).keys())
        group_ov = sorted((load_overrides().get("groups") or {}).keys())
        return "\n".join([
            _groups_line(),
            f"personas.json 单独设定：{'、'.join(pinned) if pinned else '（无）'}",
            f"运行期覆盖：{'、'.join(group_ov) if group_ov else '（无）'}",
            "看单个群：群 <群号>",
        ])

    m = ADMIN_SEARCH.match(text)
    if m:
        set_override("group", group_id, {"search": _flag_of(m.group(1))})
        print(f"[bot] owner set search for {group_id}: {m.group(1)}", flush=True)
        return f"联网：{search_label(persona_for(group_id))}"

    m = ADMIN_VISION.match(text)
    if m:
        set_override("group", group_id, {"vision": _flag_of(m.group(1))})
        print(f"[bot] owner set vision for {group_id}: {m.group(1)}", flush=True)
        return f"看图：{vision_label(persona_for(group_id))}"

    m = CMD_RESET_ACTIVITY.match(text)
    if m:
        data, bucket = _override_bucket(group_id)
        bucket.pop("reply_prob", None)
        bucket.pop("min_interval", None)
        save_overrides(data)
        base = persona_for(group_id)
        print(f"[bot] owner reset activity for {group_id}", flush=True)
        return (f"好，活跃度回到默认：{base['reply_prob']:.0%}"
                f"（约每 {_every_n(base['reply_prob'])} 条消息接一次）")

    m = CMD_SET_ACTIVITY.match(text)
    if m:
        val = float(m.group("value"))
        prob = val / 100.0 if val > 1 else val      # 30 / 30% / 0.3 都认
        prob = round(max(0.0, min(1.0, prob)), 4)
        data, bucket = _override_bucket(group_id)
        if prob <= 0:
            bucket["reply_prob"] = 0.0
            save_overrides(data)
            print(f"[bot] owner set activity for {group_id}: 0", flush=True)
            return "好，这个群改成只回 @，不主动插话。"
        bucket["reply_prob"] = prob
        save_overrides(data)
        print(f"[bot] owner set activity for {group_id}: {prob}", flush=True)
        return (f"好，这个群活跃度设为 {prob:.0%}"
                f"（约每 {_every_n(prob)} 条消息接一次）。\n"
                "说「活跃度 默认」可还原。")

    if CMD_SHOW_ACTIVITY.match(text):
        cur = persona_for(group_id)
        return (f"当前活跃度 {cur['reply_prob']:.0%}，同群冷却 {cur['min_interval']:.0f} 秒"
                f"（约每 {_every_n(cur['reply_prob'])} 条接一次）。\n"
                "改法：「活跃度 30%」「活跃度 0.5」「活跃度 默认」")

    m = CMD_SET_MODEL.match(text)
    if m:
        wanted = m.group(1).strip(" ：:，,。")
        data, bucket = _override_bucket(group_id)
        if wanted in ("默认", "default", "全局", "全局默认", "恢复默认"):
            bucket.pop("model", None)
            save_overrides(data)
            return f"好，这个会话改回默认模型 {MODEL}。"
        bucket["model"] = wanted
        save_overrides(data)
        print(f"[bot] owner set model for {group_id}: {wanted}", flush=True)
        return f"好，这里以后用 {wanted} 回。\n(只在这个会话生效，说「模型：默认」换回来)"

    m = CMD_SET_EFFORT.match(text)
    if m:
        wanted = m.group(1).strip(" ：:，,。").lower()
        data, bucket = _override_bucket(group_id)
        if wanted in ("默认", "default", "无", "关", "off", "none", "auto"):
            bucket.pop("reasoning_effort", None)
            save_overrides(data)
            return "好，这个会话的思考强度回到默认。"
        if wanted not in ("low", "medium", "high", "max"):
            return "思考强度只有 low / medium / high / max（或「默认」）。"
        bucket["reasoning_effort"] = wanted
        save_overrides(data)
        print(f"[bot] owner set reasoning_effort for {group_id}: {wanted}", flush=True)
        return f"好，这里以后用 {wanted} 思考强度。\n(只在这个会话生效，说「思考：默认」换回来)"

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

    if CMD_RESET.match(text) or ADMIN_RESET.match(text):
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


def _image_size(raw: bytes):
    """PNG/JPEG 尺寸探测，用来判断拿到的是原图还是缩略图。"""
    import struct
    try:
        if raw[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", raw[16:24])
            return w, h
        if raw[:2] == b"\xff\xd8":
            i, n = 2, len(raw)
            while i < n - 9:
                if raw[i] != 0xFF:
                    i += 1
                    continue
                marker = raw[i + 1]
                if marker == 0xFF:          # 填充字节
                    i += 1
                    continue
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:  # 无长度段
                    i += 2
                    continue
                seg_len = struct.unpack(">H", raw[i + 2:i + 4])[0]
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", raw[i + 5:i + 9])   # SOF: 高在前
                    return w, h
                i += 2 + seg_len
    except Exception:
        return None
    return None


async def fetch_image_data_uri(session, url: str) -> str | None:
    """Download one group image and turn it into a data: URI for the model."""
    try:
        async with session.get(url, timeout=30) as resp:
            if resp.status != 200:
                print(f"[bot] image http {resp.status}: {url[:80]}", flush=True)
                return None
            # 注意：content.read(n) 可能只返回一段就返回，会喂给模型半张图；必须整包读完
            raw = await resp.read()
            if len(raw) > VISION_MAX_BYTES:
                print(f"[bot] image too big ({len(raw)} B > {VISION_MAX_BYTES} B), skipped",
                      flush=True)
                return None
            mime = (resp.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip()
            if not mime.startswith("image/"):
                mime = "image/jpeg"
            size = _image_size(raw)
            dims = f"{size[0]}x{size[1]}" if size else "?"
            print(f"[bot] image ok {len(raw)} B {mime} {dims} "
                  f"(content-length={resp.headers.get('Content-Length', '?')})", flush=True)
            return f"data:{mime};base64," + base64.b64encode(raw).decode()
    except Exception as exc:
        print(f"[bot] image fetch failed: {type(exc).__name__}: {exc}", flush=True)
        return None


def wants_web(text: str, mentioned: bool, persona: dict) -> bool:
    """搜不搜由总开关 + 人设的 search 决定；这里只管「这轮要不要搜」。"""
    if not search_enabled(persona):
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


def effort_kwargs(persona: dict) -> dict:
    """Per-session thinking depth. qwen4-max honours reasoning_effort=max
    (reasoning tokens 21 -> ~158); enable_thinking/thinking.type do nothing."""
    effort = (persona.get("reasoning_effort") or "").strip()
    return {"reasoning_effort": effort} if effort else {}


# 高辨识度但容易泛滥的词：最近几条里出现过就临时禁用，靠引擎压密度而不是靠提示词
REPETITION_GUARDS = (
    ("奶茶", ("奶茶",), 5),
    ("团购券", ("团购", "券", "比价"), 5),
    ("哼", ("哼",), 4),
    ("本小姐", ("本小姐",), 5),
)
GUARD_ADVICE = {
    "奶茶": "这次别提奶茶",
    "团购券": "这次别提团购券，也别和奶茶放一句",
    "哼": "这次不要用「哼」开头或收尾",
    "本小姐": "这次用「我」自称，别用「本小姐」",
}


def avoid_hint(key: str) -> str:
    """Return an extra instruction telling the model to drop recently overused words."""
    recent = recent_replies.get(key) or []
    if not recent:
        return ""
    parts = []
    for label, tokens, window in REPETITION_GUARDS:
        tail = recent[-window:]
        if any(any(tok in reply for tok in tokens) for reply in tail):
            parts.append(GUARD_ADVICE.get(label) or f"不要出现「{label}」")
    if not parts:
        return ""
    return ("（最近你反复用了同样的口癖：" + "；".join(parts)
            + "。换成别的说法。）")


def remember_reply(key: str, answer: str) -> None:
    bucket = recent_replies.setdefault(key, [])
    bucket.append(answer)
    del bucket[:-6]


async def send(ws, action: str, params: dict) -> None:
    payload = {"action": action, "params": params, "echo": str(time.time())}
    await ws.send_str(json.dumps(payload, ensure_ascii=False))


def strip_name_prefix(answer: str, name: str) -> str:
    """Drop a leading "名字：" the model sometimes adds, and outer quotes."""
    answer = re.sub(rf"^\s*[【\[]?\s*{re.escape(name)}\s*[】\]]?\s*[:：]\s*", "", answer)
    answer = answer.strip()
    if len(answer) >= 2 and answer[0] in "“\"「" and answer[-1] in "”\"」":
        if sum(answer.count(q) for q in "“”\"「」") <= 2:
            answer = answer[1:-1].strip()
    return answer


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
    hint = avoid_hint(key)
    if hint:
        system_prompt += "\n" + hint

    use_vision = bool(images) and vision_enabled(persona)
    base_model = persona.get("model") or MODEL     # 分群/分会话可用不同模型
    model = VISION_MODEL if use_vision else base_model
    user_content = None          # 无图走纯文本；必须有初值，否则下面会 UnboundLocal
    if use_vision:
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
            model = base_model
    if user_content is None:
        user_content = (f"群聊记录：\n{convo}\n\n"
                        f"现在轮到你以「{persona['name']}」的身份在群里说一句。"
                        "只输出你要说的那句话本身：不要加名字前缀，不要解释，不要旁白，"
                        "不要用引号把整句包起来。")

    try:
        resp = await llm.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            temperature=0.75,
            timeout=90,
            **effort_kwargs(persona),
            **search_kwargs(use_search if not use_vision else False),
        )
        answer = (resp.choices[0].message.content or "").strip()
    except Exception as exc:
        print(f"[bot] LLM error: {type(exc).__name__}: {exc}", flush=True)
        return

    if not answer:
        return
    answer = strip_name_prefix(answer, persona["name"])
    if not answer:
        return
    last_spoke[key] = now
    remember_reply(key, answer)
    await send(ws, "send_group_msg", {
        "group_id": int(key.split(":")[1]),
        "message": [{"type": "text", "data": {"text": answer}}],
    })
    tags = persona["name"] + ("|web" if use_search and not use_vision else "") \
        + ("|pic" if use_vision else "")
    print(f"[bot] -> {key} [{tags}]: {answer[:100]}", flush=True)
    # 把自己刚说的话写回上下文：否则每条回复都是"失忆"的，会重复、会自相矛盾
    transcript.append(f"{persona['name']}: {answer}")
    del transcript[:-HISTORY_SIZE * 2]


async def handle_event(ws, event: dict) -> None:
    post_type = event.get("post_type")
    if post_type == "request":
        await handle_request(ws, event)
        return
    if post_type != "message":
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
        key = f"group:{gid}"
        persona = persona_for(gid)
        if not plain and (not images or not vision_enabled(persona)):
            return
        nickname = (event.get("sender") or {}).get("card") or \
                   (event.get("sender") or {}).get("nickname") or str(uid)

        # @帮助：主人看完整指令表，别人看一句提示
        if (mentioned or is_owner(uid)) and ADMIN_HELP_RE.match(plain):
            await send_group_text(ws, gid, GROUP_HELP if is_owner(uid) else GROUP_HELP_HINT)
            print(f"[bot] -> {key} [help] owner={is_owner(uid)}", flush=True)
            return

        # owner commands are deterministic and always answered
        if is_owner(uid):
            confirmation = handle_owner_command(gid, text)
            if confirmation:
                await send_group_text(ws, gid, confirmation)
                print(f"[bot] -> {key} [owner-cmd]: {confirmation[:80]}", flush=True)
                return
        elif mentioned and COMMAND_HINT.search(text):
            await send_group_text(ws, gid, "这个得我主人说了算，你说了不算哦")
            print(f"[bot] -> {key} [refused {uid}]: persona change denied", flush=True)
            return

        histories.setdefault(key, []).append(f"{nickname}: {text}")
        del histories[key][:-HISTORY_SIZE * 2]
        print(f"[bot] <- {key} {nickname}: {text[:60]}"
              f"{' (@me)' if mentioned else ''}{f' [图x{len(images)}]' if images else ''}",
              flush=True)
        await decide_and_reply(ws, key, histories[key], force=mentioned,
                               use_search=wants_web(text, mentioned, persona),
                               persona=persona, images=images)

    elif msg_type == "private":
        uid = str(event.get("user_id"))
        if uid == str(self_id):
            return

        # 默认：私聊 = 主人的管理通道，纯控制台，不扮演、不调模型
        if PRIVATE_MODE != "chat":
            card_group = extract_invite_card(event.get("message")) if is_owner(uid) else ""
            if card_group:
                await handle_invite_card(ws, uid, card_group)
                return
            if not text:
                # 卡片/链接/分享群这类消息没有文本，把原始段打出来方便排查
                print(f"[bot] <- private:{uid} [raw] "
                      f"{json.dumps(event.get('message'), ensure_ascii=False)[:400]}", flush=True)
            await handle_admin_private(ws, uid, text, images)
            return

        if not text:
            return
        key = f"private:{uid}"
        print(f"[bot] <- {key} {text[:60]}", flush=True)

        if is_owner(uid):
            confirmation = handle_owner_command("__private__", text)
            if confirmation:
                await send_private(ws, uid, confirmation)
                return

        histories.setdefault(key, []).append(f"对方: {text}")
        del histories[key][:-HISTORY_SIZE * 2]
        persona = persona_for("__private__")
        use_search = wants_web(text, True, persona)
        convo = "\n".join(histories[key][-HISTORY_SIZE:])
        priv_prompt = persona["prompt"] + (SEARCH_HINT if use_search else "")
        priv_hint = avoid_hint(key)
        if priv_hint:
            priv_prompt += "\n" + priv_hint
        user_content = (f"对话记录：\n{convo}\n\n"
                        f"现在轮到你以「{persona['name']}」的身份回一句。"
                        "只输出你要说的那句话本身：不要加名字前缀，不要解释，不要旁白。")
        try:
            resp = await llm.chat.completions.create(
                model=persona.get("model") or MODEL,
                messages=[
                    {"role": "system", "content": priv_prompt},
                    {"role": "user", "content": user_content},
                ],
                temperature=0.75,
                timeout=60,
                **effort_kwargs(persona),
                **search_kwargs(use_search),
            )
            answer = (resp.choices[0].message.content or "").strip()
        except Exception as exc:
            print(f"[bot] LLM error: {type(exc).__name__}: {exc}", flush=True)
            return
        answer = strip_name_prefix(answer, persona["name"])
        if answer:
            await send(ws, "send_private_msg", {
                "user_id": int(uid),
                "message": [{"type": "text", "data": {"text": answer}}],
            })
            print(f"[bot] -> {key} [{persona['name']}]: {answer[:100]}", flush=True)
            remember_reply(key, answer)
            histories[key].append(f"{persona['name']}: {answer}")
            del histories[key][:-HISTORY_SIZE * 2]


async def flush_loop() -> None:
    """定期把 agent 结果出箱推给主人，断线也不用怕丢。"""
    while True:
        await asyncio.sleep(15)
        try:
            await flush_outbox()
        except Exception as exc:
            print(f"[bot] flush loop error: {type(exc).__name__}: {exc}", flush=True)


async def run() -> None:
    global self_id, CURRENT_WS
    backoff = 3
    asyncio.create_task(flush_loop())
    asyncio.create_task(group_refresh_loop())
    while True:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.ws_connect(WS_URL, heartbeat=30) as ws:
                    CURRENT_WS = ws
                    print(f"[bot] connected to {WS_URL}", flush=True)
                    await flush_outbox(ws)
                    base = persona_for("")
                    search_desc = ("off" if not search_enabled(base) else
                                   f"on (on_at={SEARCH_ON_AT}, {len(SEARCH_KEYWORDS)} keywords)")
                    print(f"[bot] model={MODEL} search={search_desc} "
                          f"personas={PERSONAS_FILE} "
                          f"owner={','.join(sorted(OWNER_QQ)) or '(none)'} "
                          f"vision={'on:' + VISION_MODEL if vision_enabled() else 'off'} "
                          f"private={PRIVATE_MODE}",
                          flush=True)
                    load_persona_library()
                    print(f"[bot] 管理通道：主人私聊走控制台（发「帮助」看指令）"
                          if PRIVATE_MODE == "admin" else
                          f"[bot] 私聊按人设闲聊（PRIVATE_MODE=chat）", flush=True)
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
                        elif str(data.get("echo") or "") in _pending_rpc:
                            fut = _pending_rpc.get(str(data.get("echo")))
                            if fut is not None and not fut.done():
                                fut.set_result(data)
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
