"""Offline checks for the management channel, the cloud agent and group invites.

Runs the bot module with aiohttp/openai stubbed out, in a throwaway DATA_DIR,
so the parsers / persona layering / invite flow can be tested without QQ or an
LLM. Nothing here touches the network: agent calls fail fast and are asserted
as such.
"""

import asyncio
import importlib.util
import json
import os
import shutil
import sys
import types

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

# --- stub the two third-party imports the module needs at import time ---
aiohttp = types.ModuleType("aiohttp")


class _FakeSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


aiohttp.ClientSession = _FakeSession
aiohttp.WSMsgType = types.SimpleNamespace(TEXT="TEXT")

openai = types.ModuleType("openai")


class _AsyncOpenAI:
    def __init__(self, *args, **kwargs):
        self.chat = types.SimpleNamespace(
            completions=types.SimpleNamespace(create=None))


openai.AsyncOpenAI = _AsyncOpenAI

sys.modules["aiohttp"] = aiohttp
sys.modules["openai"] = openai

tmp = os.path.join(ROOT, "_test_tmp", "case")
shutil.rmtree(tmp, ignore_errors=True)
os.makedirs(tmp, exist_ok=True)
data_dir = os.path.join(tmp, "data")
persona_dir = os.path.join(data_dir, "personas")
os.makedirs(persona_dir, exist_ok=True)
character_dir = os.path.join(data_dir, "characters")
os.makedirs(character_dir, exist_ok=True)

personas_file = os.path.join(tmp, "personas.json")
with open(personas_file, "w", encoding="utf-8") as fh:
    json.dump({
        "_说明": "test",
        "default": {"name": "千问", "prompt": "我是默认人设，用来测试分层合并。",
                    "reply_prob": 0.18, "min_interval": 25, "search": False},
        "groups": {},
    }, fh, ensure_ascii=False)

with open(os.path.join(persona_dir, "角色甲.md"), "w", encoding="utf-8") as fh:
    fh.write("# 角色甲\n角色甲的人格提示词：冷淡、话少、看人时先笑一下。\n")
with open(os.path.join(character_dir, "角色甲.md"), "w", encoding="utf-8") as fh:
    fh.write("# 角色记忆 · 角色甲\n\n### 外在特征\n"
             "- 角色甲常穿墨色长衫，戴一枚青玉簪。\n")
with open(os.path.join(character_dir, "角色乙.md"), "w", encoding="utf-8") as fh:
    fh.write("# 角色记忆 · 角色乙\n\n### 外在特征\n"
             "- 角色乙披着青布斗篷，腰间别着一柄旧剑。\n")

os.environ.update({
    "DATA_DIR": data_dir,
    "PERSONAS_FILE": personas_file,
    "PERSONA_DIR": persona_dir,
    "CHARACTER_DIR": character_dir,
    "OWNER_QQ": "100000001",
    "API_KEY": "sk-test",
    "PRIVATE_MODE": "admin",
})

SRC = os.environ.get("BOT_SRC") or os.path.join(ROOT, "onebot_bot.py")
_spec = importlib.util.spec_from_file_location("onebot_bot_under_test", SRC)
bot = importlib.util.module_from_spec(_spec)
sys.modules["onebot_bot_under_test"] = bot
_spec.loader.exec_module(bot)
print(f"testing {SRC}")

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"  ok   {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL {name} {detail}")


def overrides():
    with open(os.path.join(data_dir, "persona_overrides.json"), encoding="utf-8") as fh:
        return json.load(fh)


print("== 1. 帮助 / 状态 ==")
help_text = bot.handle_admin_command("/帮助")
check("帮助含群指令", "/群 <群号>" in help_text and "管理通道" in help_text)
check("帮助含跑任务", "/跑 <任务>" in help_text)
status = bot.handle_admin_command("/状态")
check("状态含主人", bot.owner_id() in status)
check("状态含默认人设", "千问" in status)
check("状态含人格库", "角色甲" in status)

print("== 2. 默认人格写入 + 分层 ==")
reply = bot.handle_admin_command("/人格：默认改成这个说明了，群聊里就这么说话")
check("确认文案", "默认人设已更新" in reply, reply)
check("默认层生效", "群聊里就这么说话" in bot.persona_for("")["prompt"])
check("群继承默认层", "群聊里就这么说话" in bot.persona_for("100000001")["prompt"])

print("== 3. 单群覆盖优先 ==")
bot.handle_admin_command("/群 100000001 人格：这个群专用的人设，别处不要用")
check("群覆盖生效", "这个群专用" in bot.persona_for("100000001")["prompt"])
check("别群不受影响", "这个群专用" not in bot.persona_for("999999")["prompt"])
check("默认层不变", "群聊里就这么说话" in bot.persona_for("")["prompt"])

print("== 4. 群静音 / 活跃 ==")
bot.handle_admin_command("/群 100000001 闭嘴")
check("群静音", bot.persona_for("100000001")["reply_prob"] == 0.0)
bot.handle_admin_command("/群 100000001 活跃点")
check("群活跃", abs(bot.persona_for("100000001")["reply_prob"] - 0.35) < 1e-9)

print("== 5. 人格库切换（默认） ==")
reply = bot.handle_admin_command("/切换人格：角色甲")
check("切换确认", "角色甲" in reply, reply)
check("默认人设换成角色甲", bot.persona_for("")["name"] == "角色甲")
check("提示词来自人格库", "冷淡" in bot.persona_for("")["prompt"])
check("群里专用覆盖仍优先", bot.persona_for("100000001")["name"] == "角色甲")
check("群自有 prompt 仍在", "这个群专用" in bot.persona_for("100000001")["prompt"])

print("== 5b. 切换人格：长描述 / 错名字 ==")
reply = bot.handle_admin_command("/切换人格：你是一个嘴硬心软的管家，说话不超过二十个字")
check("长描述当人设", "人设已按这句描述更新" in reply, reply)
check("描述已生效", "嘴硬心软" in bot.persona_for("")["prompt"])
reply = bot.handle_admin_command("/群 100000001 切换人格：千千")
check("短错名被点名", "人格库里没有" in reply, reply)

print("== 6. 联网总开关压过人设 search=false ==")
check("初始联网=关", bot.search_enabled(bot.persona_for("")) is False)
reply = bot.handle_admin_command("/联网 开")
check("开确认", "联网总开关：开" in reply, reply)
check("人设 false 也放开", bot.search_enabled(bot.persona_for("")) is True)
check("wants_web 跟随", bot.wants_web("随便聊聊", True, bot.persona_for("")) is True)
reply = bot.handle_admin_command("/联网 跟随")
check("跟随回人设", bot.search_enabled(bot.persona_for("")) is False, reply)

print("== 7. 看图开关 ==")
check("初始看图=开", bot.vision_enabled() is True)
bot.handle_admin_command("/看图 关")
check("关掉看图", bot.vision_enabled() is False)
bot.handle_admin_command("/看图 跟随")
check("回到环境变量", bot.vision_enabled() is True)

print("== 8. 改名 / 重置 ==")
bot.handle_admin_command("/改名：小千")
check("改名生效", bot.persona_for("")["name"] == "小千")
reply = bot.handle_admin_command("/重置")
check("重置确认", "千问" in reply, reply)
check("回到 personas.json", bot.persona_for("")["name"] == "千问")
check("默认覆盖已清空", "default" not in overrides())

print("== 9. 未知输入不外泄人设 ==")
reply = bot.handle_admin_command("今天天气不错啊")
check("未知有兜底", "帮助" in reply, reply)
reply = bot.handle_admin_command("/help")
check("斜杠帮助", "管理通道" in reply, reply)
reply = bot.handle_admin_command("？")
check("问号不再当帮助", "管理通道" not in reply, reply)

print("== 10. 群列表 / 单群状态 ==")
reply = bot.handle_admin_command("/群 100000001")
check("群状态含群号", "100000001" in reply and "插话" in reply)
reply = bot.handle_admin_command("/群列表")
check("群列表可用", "personas.json" in reply)

print("== 11. 私聊入口（主人 / 非主人） ==")


class FakeWS:
    def __init__(self):
        self.sent = []

    async def send_str(self, payload):
        self.sent.append(json.loads(payload))

    def actions(self):
        return [m.get("action") for m in self.sent]

    def texts(self):
        return [m["params"]["message"][0]["data"]["text"] for m in self.sent
                if m.get("action") == "send_private_msg"]


async def private_flow():
    ws = FakeWS()
    await bot.handle_admin_private(ws, bot.owner_id(), "/状态", [])
    check("主人收到状态", len(ws.texts()) == 1 and "管理通道" in ws.texts()[0])

    ws2 = FakeWS()
    await bot.handle_admin_private(ws2, "10001", "在吗", [])
    check("非主人被拒", ws2.texts() and "主人" in ws2.texts()[0], ws2.texts())
    await bot.handle_admin_private(ws2, "10001", "在吗", [])
    check("拒绝有冷却", len(ws2.sent) == 1, len(ws2.sent))

    ws3 = FakeWS()
    await bot.handle_admin_private(ws3, bot.owner_id(), "", ["http://x/y.jpg"])
    check("图片不当指令", "文字指令" in ws3.texts()[0])


asyncio.run(private_flow())

print("== 12. 纯文字回复不再崩（UnboundLocalError 回归） ==")


async def reply_flow():
    ws = FakeWS()

    async def fake_create(**kwargs):
        return types.SimpleNamespace(choices=[types.SimpleNamespace(
            message=types.SimpleNamespace(content="测试回复"))])

    bot.llm.chat.completions.create = fake_create
    await bot.decide_and_reply(ws, "group:100000001", ["甲: 你好"], True, False,
                               bot.persona_for("100000001"))
    sent = [m["params"]["message"][0]["data"]["text"] for m in ws.sent
            if m.get("action") == "send_group_msg"]
    check("无图也能回复", sent == ["测试回复"], sent)


asyncio.run(reply_flow())

print("== 13. 云端 agent 指令解析 ==")
a = bot.handle_admin_command("/跑 看一下 qqbot-group 最近 10 行日志")
check("跑 -> AgentAction", isinstance(a, bot.AgentAction) and a.kind == "run"
      and a.arg.startswith("看一下"), a)
a = bot.handle_admin_command("/继续 再查一次")
check("继续 -> continue", isinstance(a, bot.AgentAction) and a.kind == "continue", a)
check("任务 -> list", getattr(bot.handle_admin_command("/任务"), "kind", None) == "list")
r = bot.handle_admin_command("/结果 r3")
check("结果 r3", getattr(r, "kind", None) == "result" and r.arg == "r3", r)
check("停 r3", getattr(bot.handle_admin_command("/停 r3"), "kind", None) == "stop")

print("== 14. agent 结果出箱（断线不丢） ==")


async def outbox_flow():
    w = FakeWS()
    await bot.outbox_put(bot.owner_id(), "结果文本")
    bot.CURRENT_WS = w
    await bot.flush_outbox()
    check("出箱送达", w.texts() and "结果文本" in w.texts()[0])
    check("出箱清空", not os.listdir(bot.AGENT_OUTBOX))

    w2 = FakeWS()
    await bot.run_agent_action(w2, bot.owner_id(), bot.AgentAction("run", "看看日志"))
    text = w2.texts()[0] if w2.texts() else ""
    check("agent 离线有提示", "没响应" in text, text[:80])


asyncio.run(outbox_flow())

print("== 15. 加群：邀请事件 / 邀请卡片 / 手动加群 ==")
OWNER = bot.owner_id()
RPC_CALLS = []


async def fake_rpc(ws, action, params, timeout=15.0):
    RPC_CALLS.append((action, params))
    return {"status": "ok", "retcode": 0,
            "data": {"errCode": 0, "errMsg": "",
                     "result": {"result": 1, "verifyInfo": {"type": 0, "url": ""}}}}


bot.rpc = fake_rpc


def invite_event(uid, gid=111222333, flag="seq1|111222333|2", sub="invite"):
    return {"post_type": "request", "request_type": "group", "sub_type": sub,
            "group_id": gid, "user_id": uid, "comment": "来玩", "flag": flag}


def invite_card(gid=100000003):
    payload = json.dumps({
        "app": "com.tencent.tuwen.lua", "prompt": "[链接]邀请你加入群聊", "bizsrc": "qun.invite",
        "meta": {"news": {"desc": "邀请你加入群聊", "jumpUrl":
                          f"mqqapi://group/invite_join?src_type=internal&version=1"
                          f"&groupcode={gid}&msgseq=1797147915284588&senderuin=100000001"}},
    }, ensure_ascii=False)
    return [{"type": "json", "data": {"data": payload}}]


check("卡片能取群号", bot.extract_invite_card(invite_card()) == "100000003")
check("普通 json 不当卡片",
      bot.extract_invite_card([{"type": "json", "data": {"data": '{"app":"x"}'}}]) == "")
check("加群指令", getattr(bot.handle_admin_command("/加群 123456789"), "kind", None) == "join")


async def invite_flow():
    # 1) 主人邀请 → 走内核 joinGroup（不再依赖 set_group_add_request）
    RPC_CALLS.clear()
    w = FakeWS()
    bot.CURRENT_WS = w
    await bot.handle_event(w, invite_event(OWNER, gid=222333444, flag="s|222333444|2"))
    joins = [c for c in RPC_CALLS if c[1].get("method") == "joinGroup"]
    check("主人邀请走 joinGroup", bool(joins), RPC_CALLS)
    check("带对了群号", joins and joins[0][1]["args"][0]["groupCode"] == "222333444", joins[:1])
    check("主人收到结果", any("申请" in t or "已加入" in t for t in w.texts()), w.texts())
    check("邀请记录已清", not bot.load_invites())

    # 2) 陌生人邀请 → 不动内核，先问主人
    RPC_CALLS.clear()
    w2 = FakeWS()
    bot.CURRENT_WS = w2
    await bot.handle_event(w2, invite_event(10001, gid=333444555, flag="s|333444555|2"))
    check("陌生人不触发加群", not RPC_CALLS, RPC_CALLS)
    check("主人收到询问", any("有人" in t for t in w2.texts()), w2.texts())
    check("邀请已记录", "333444555" in bot.load_invites())

    # 3) 大号发邀请卡片 → 自动加群
    RPC_CALLS.clear()
    w3 = FakeWS()
    bot.CURRENT_WS = w3
    await bot.handle_event(w3, {"post_type": "message", "message_type": "private",
                                "user_id": int(OWNER), "message": invite_card()})
    joins = [c for c in RPC_CALLS if c[1].get("method") == "joinGroup"]
    check("卡片触发 joinGroup", joins and joins[0][1]["args"][0]["groupCode"] == "100000003", RPC_CALLS)
    check("卡片有回执", any("已" in t for t in w3.texts()), w3.texts())

    # 4) 手动「/加群 <群号>」
    RPC_CALLS.clear()
    w4 = FakeWS()
    bot.CURRENT_WS = w4
    await bot.handle_admin_private(w4, OWNER, "/加群 444555666", [])
    check("手动加群", any(c[1].get("args", [{}])[0].get("groupCode") == "444555666"
                         for c in RPC_CALLS if c[1].get("method") == "joinGroup"), RPC_CALLS)


asyncio.run(invite_flow())

print("== 16. 群里 @ 改配置 + @帮助 ==")
GID = "100000002"
OTHER = "100000003"
bot.self_id = 100000004


def group_event(uid, text, gid=GID):
    return {"post_type": "message", "message_type": "group", "group_id": int(gid),
            "user_id": int(uid), "sender": {"card": "", "nickname": "测试员"},
            "message": [{"type": "at", "data": {"qq": str(bot.self_id)}},
                        {"type": "text", "data": {"text": " " + text}}]}


def group_event_noat(uid, text, gid=GID):
    return {"post_type": "message", "message_type": "group", "group_id": int(gid),
            "user_id": int(uid), "sender": {"card": "", "nickname": "测试员"},
            "message": [{"type": "text", "data": {"text": " " + text}}]}


def gtexts(ws):
    return [m["params"]["message"][0]["data"]["text"] for m in ws.sent
            if m.get("action") == "send_group_msg"]


async def group_flow():
    w = FakeWS()
    await bot.handle_event(w, group_event(OWNER, "/帮助"))
    check("群里 @帮助 有指令表", any("群设置" in t for t in gtexts(w)), gtexts(w)[:2])

    w2 = FakeWS()
    await bot.handle_event(w2, group_event(10001, "/帮助"))
    check("非主人 @帮助 只给提示",
          any("主人 @ 我" in t for t in gtexts(w2)) and
          not any("群设置" in t for t in gtexts(w2)), gtexts(w2)[:2])

    orig_decide = bot.decide_and_reply

    async def no_decide(*args, **kwargs):
        return None

    bot.decide_and_reply = no_decide
    try:
        w_noat = FakeWS()
        await bot.handle_event(w_noat, group_event_noat(OWNER, "/帮助"))
        check("群里不 @ /帮助不发指令表",
              not any("群设置" in t for t in gtexts(w_noat)), gtexts(w_noat)[:2])

        w_noslash = FakeWS()
        await bot.handle_event(w_noslash, group_event(OWNER, "帮助"))
        check("群里 @ 不带 / 帮助不发指令表",
              not any("群设置" in t for t in gtexts(w_noslash)), gtexts(w_noslash)[:2])

        w_q = FakeWS()
        await bot.handle_event(w_q, group_event(OWNER, "？"))
        check("群里 @ 问号不发指令表",
              not any("群设置" in t for t in gtexts(w_q)), gtexts(w_q)[:2])

        w_help = FakeWS()
        await bot.handle_event(w_help, group_event(OWNER, "/help"))
        check("群里 @ 英文 /help 不发指令表",
              not any("群设置" in t for t in gtexts(w_help)), gtexts(w_help)[:2])
    finally:
        bot.decide_and_reply = orig_decide

    w3 = FakeWS()
    await bot.handle_event(w3, group_event(OWNER, "/人格：群里专用设定，谁也别想改"))
    check("群里改人格生效", "群里专用设定" in bot.persona_for(GID)["prompt"])
    check("别的群不受影响", "群里专用设定" not in bot.persona_for(OTHER)["prompt"])

    w4 = FakeWS()
    await bot.handle_event(w4, group_event(10001, "/人格：我要造反"))
    check("非主人改人格被拒", any("主人" in t for t in gtexts(w4)), gtexts(w4)[:2])
    check("人格没被改", "我要造反" not in bot.persona_for(GID)["prompt"])

    w5 = FakeWS()
    other_net = bot.search_enabled(bot.persona_for(OTHER))
    await bot.handle_event(w5, group_event(OWNER, "/联网 关"))
    check("本群联网关", bot.search_enabled(bot.persona_for(GID)) is False)
    check("别群不受影响", bot.search_enabled(bot.persona_for(OTHER)) == other_net)
    await bot.handle_event(w5, group_event(OWNER, "/看图 关"))
    check("本群看图关", bot.vision_enabled(bot.persona_for(GID)) is False)
    check("别群看图仍开", bot.vision_enabled(bot.persona_for(OTHER)) is True)

    w6 = FakeWS()
    await bot.handle_event(w6, group_event(OWNER, "/状态"))
    st = gtexts(w6)[-1] if gtexts(w6) else ""
    check("群里状态含配置", "插话" in st and "看图" in st, st[:80])

    w7 = FakeWS()
    await bot.handle_event(w7, group_event(OWNER, "/活跃度 40%"))
    check("群里改活跃度", abs(bot.persona_for(GID)["reply_prob"] - 0.4) < 1e-9)

    w8 = FakeWS()
    await bot.handle_event(w8, group_event(OWNER, "/重置"))
    check("重置后回到默认", "群里专用设定" not in bot.persona_for(GID)["prompt"])
    check("重置后概率回默认", abs(bot.persona_for(GID)["reply_prob"] - 0.18) < 1e-9)

    w9 = FakeWS()
    await bot.handle_event(w9, group_event(OWNER, f"/群 {OTHER} 闭嘴"))
    check("跨群改生效", bot.persona_for(OTHER)["reply_prob"] == 0.0)
    check("本群没被牵连", abs(bot.persona_for(GID)["reply_prob"] - 0.18) < 1e-9)

    w10 = FakeWS()
    await bot.handle_event(w10, group_event(OWNER, "/模型：qwen4-max"))
    check("不带平台被拒", "指定平台" in (gtexts(w10)[-1] if gtexts(w10) else ""), gtexts(w10)[-2:])
    check("被拒时模型没变", not bot.persona_for(GID).get("model"))
    await bot.handle_event(w10, group_event(OWNER, "/模型：百炼/qwen4-max"))
    check("群里改模型", bot.persona_for(GID)["model"] == "qwen4-max")
    check("平台记录为百炼", bot.persona_for(GID)["model_platform"] == "bailian")
    check("解析 平台/模型",
          bot.parse_model_spec("deepseek/deepseek-flash") == ("deepseek", "deepseek-flash", None))
    check("解析 中文平台",
          bot.parse_model_spec("百炼/qwen3.8-flash") == ("bailian", "qwen3.8-flash", None))
    check("解析 agy 平台",
          bot.parse_model_spec("agy/gemini-4-neon-medium")
          == ("agy", "gemini-4-neon-medium", None))
    check("解析 antigravity 平台别名",
          bot.parse_model_spec("antigravity/gemini-4-neon-medium")[0] == "agy")
    check("解析 agy 中文模型别名",
          bot.parse_model_spec("agy/氖基米") == ("agy", "氖基米", None))
    check("氖基米默认 Neon medium",
          bot.resolve_agy_model("氖基米") == ("gemini-4-neon-medium", None))
    check("碳基米默认 Carbon medium",
          bot.resolve_agy_model("碳基米") == ("gemini-4-carbon-medium", None))
    check("氢基米默认 Hydrogen medium",
          bot.resolve_agy_model("氢基米") == ("gemini-4-hydrogen-medium", None))
    check("氖基米可指定档位",
          bot.resolve_agy_model("氖基米-high") == ("gemini-4-neon-high", None))
    check("氢基米可指定 xhigh",
          bot.resolve_agy_model("氢基米-xhigh") == ("gemini-4-hydrogen-xhigh", None))
    for raw_model, canonical in [
        ("氖基米 低", "gemini-4-neon-low"),
        ("氖基米 中", "gemini-4-neon-medium"),
        ("氖基米 高", "gemini-4-neon-high"),
        ("氖基米 超高", "gemini-4-neon-xhigh"),
        ("氖基米 max", "gemini-4-neon-xhigh"),
        ("氖基米-中", "gemini-4-neon-medium"),
        ("碳基米 高", "gemini-4-carbon-high"),
        ("氢基米 超高", "gemini-4-hydrogen-xhigh"),
        ("gemini-4-neon", "gemini-4-neon-medium"),
        ("gemini-4-neon 低", "gemini-4-neon-low"),
        ("gemini-4-neon-extra-high", "gemini-4-neon-xhigh"),
        ("gemini-4-carbon 中", "gemini-4-carbon-medium"),
        ("gemini-4-hydrogen MAX", "gemini-4-hydrogen-xhigh"),
        ("claude-opus-5-5", "claude-opus-5-5-medium"),
        ("claude-sonnet-5-5 高", "claude-sonnet-5-5-high"),
    ]:
        check("档位解析：%s" % raw_model,
              bot.resolve_agy_model(raw_model) == (canonical, None),
              bot.resolve_agy_model(raw_model))
    carbon_xhigh, carbon_err = bot.resolve_agy_model("碳基米-xhigh")
    check("Carbon 不存在 xhigh 时给提示", carbon_xhigh is None
          and "没有「xhigh」档" in carbon_err, carbon_err)
    carbon_cn_xhigh, carbon_cn_err = bot.resolve_agy_model("碳基米 超高")
    check("Carbon 中文超高也按 xhigh 校验", carbon_cn_xhigh is None
          and "没有「xhigh」档" in carbon_cn_err, carbon_cn_err)
    bad_tier, bad_tier_err = bot.resolve_agy_model("氖基米 超快")
    check("拒绝未知档位", bad_tier is None and "不认识" in bad_tier_err, bad_tier_err)
    dup_tier, dup_tier_err = bot.resolve_agy_model("氖基米-high 高")
    check("拒绝重复指定档位", dup_tier is None and "只指定一次" in dup_tier_err, dup_tier_err)
    check("氦基米默认与各档位解析正常",
          bot.resolve_agy_model("氦基米") == ("gemini-helium-medium", None)
          and bot.resolve_agy_model("氦基米-low") == ("gemini-helium-low", None)
          and bot.resolve_agy_model("氦基米-high") == ("gemini-helium-high", None)
          and bot.resolve_agy_model("氦基米 高") == ("gemini-helium-high", None)
          and bot.resolve_agy_model("氦基米 超高") == ("gemini-helium-xhigh", None)
          and bot.resolve_agy_model("gemini-helium") == ("gemini-helium-medium", None)
          and bot.resolve_agy_model("gemini-helium 超高") == ("gemini-helium-xhigh", None))
    check("Helium 模型名显示氦基米",
          bot.model_label({"model": "gemini-helium-medium", "model_platform": "agy"})
          == "agy/氦基米（gemini-helium-medium）"
          and bot.model_label({"model": "gemini-helium-xhigh", "model_platform": "agy"})
          == "agy/氦基米-xhigh（gemini-helium-xhigh）")
    check("模型名显示中文别名",
          bot.model_label({"model": "gemini-4-neon-medium", "model_platform": "agy"})
          == "agy/氖基米（gemini-4-neon-medium）")
    check("只写 agy 会列出氦基米别名",
          "氦基米" in bot.parse_model_spec("agy")[2]
          and "预留" not in bot.parse_model_spec("agy")[2])
    check("只写模型报错", bot.parse_model_spec("qwen4-max")[2] is not None)

    # agy 的路由不经过 OpenAI client；用桩验证切模型校验和统一入口的分流。
    unavailable = bot.handle_owner_command(GID, "/模型：agy/gemini-4-neon-medium")
    check("agy 不可用时拒绝切换", "不可用" in unavailable
          and bot.persona_for(GID).get("model") == "qwen4-max", unavailable)
    real_agy_available = bot.agy_available
    bot.agy_available = lambda: True
    try:
        reply = bot.handle_owner_command(GID, "/模型：agy/氖基米")
        check("切换 agy 模型", bot.persona_for(GID).get("model") == "gemini-4-neon-medium"
              and bot.persona_for(GID).get("model_platform") == "agy"
              and "agy/氖基米（gemini-4-neon-medium）" in reply, reply)
        await bot.handle_event(w10, group_event(OWNER, "/模型：agy/氖基米 高"))
        check("切模型空格跟中文档位", bot.persona_for(GID).get("model") == "gemini-4-neon-high"
              and "agy/氖基米-high（gemini-4-neon-high）" in (gtexts(w10)[-1] if gtexts(w10) else ""),
              gtexts(w10)[-1:])
        await bot.handle_event(w10, group_event(OWNER, "/模型：agy/gemini-4-neon 中"))
        check("裸模型族默认或显式中均落 medium",
              bot.persona_for(GID).get("model") == "gemini-4-neon-medium"
              and "思考 随模型档位（medium）" in bot.describe_persona(bot.persona_for(GID)),
              bot.describe_persona(bot.persona_for(GID)))
        ignored = bot.handle_owner_command(GID, "/思考：max")
        check("agy 不套用旧平台思考强度", "档位要在切模型时一起指定" in ignored
              and bot.persona_for(GID).get("reasoning_effort") is None, ignored)
        check("agy 状态显示随模型档位",
              "思考 随模型档位（medium）" in bot.describe_persona(bot.persona_for(GID)))
        bad = bot.handle_owner_command(GID, "/模型：agy/not-a-model")
        check("拒绝未知 agy 模型", "没有配置" in bad
              and bot.persona_for(GID).get("model") == "gemini-4-neon-medium", bad)
        reply = bot.handle_owner_command(GID, "/模型：agy/氢基米-xhigh")
        check("带档位别名保存为完整 slug",
              bot.persona_for(GID).get("model") == "gemini-4-hydrogen-xhigh"
              and "agy/氢基米-xhigh（gemini-4-hydrogen-xhigh）" in reply, reply)
        reply = bot.handle_owner_command(GID, "/模型：agy/氦基米 高")
        check("氦基米切换并显示别名",
              bot.persona_for(GID).get("model") == "gemini-helium-high"
              and bot.persona_for(GID).get("model_platform") == "agy"
              and "agy/氦基米-high（gemini-helium-high）" in reply, reply)
        reply = bot.handle_owner_command(GID, "/模型：agy/碳基米")
        check("碳基米切换并显示别名",
              bot.persona_for(GID).get("model") == "gemini-4-carbon-medium"
              and "agy/碳基米（gemini-4-carbon-medium）" in reply, reply)
    finally:
        bot.agy_available = real_agy_available
    check("agy 不走 OpenAI client", bot.client_for_model("gemini-4-neon-medium", "agy")
          == (None, False))

    async def _fake_agy(model, system_prompt, user_content, reasoning_effort=None):
        return f"mock:{model}:{reasoning_effort}:{system_prompt}:{user_content}"

    real_agy_chat = bot.agy_chat
    bot.agy_chat = _fake_agy
    try:
        routed = await bot.chat_complete(
            "gemini-4-neon-medium", "agy", "人设", "群聊",
            reasoning_effort="max", use_search=True)
        check("agy 回复不传旧 reasoning_effort", routed
              == "mock:gemini-4-neon-medium:None:人设:群聊", routed)
    finally:
        bot.agy_chat = real_agy_chat
    check("agy 会话级拒绝所有工具", all(rule in bot.AGY_SAFE_SETTINGS for rule in (
        "read_file(*)", "write_file(*)", "read_url(*)", "execute_url(*)",
        "command(*)", "unsandboxed(*)", "mcp(*)")))
    bot.handle_owner_command(GID, "/模型：百炼/qwen4-max")
    await bot.handle_event(w10, group_event(OWNER, "/思考：high"))
    check("群里改思考强度", bot.persona_for(GID)["reasoning_effort"] == "high")


asyncio.run(group_flow())

print("== 17. 冷却时间指令 ==")


async def cooldown_flow():
    w = FakeWS()
    await bot.handle_event(w, group_event(OWNER, "/冷却 45"))
    check("群里冷却 45", abs(bot.persona_for(GID)["min_interval"] - 45) < 1e-9,
          bot.persona_for(GID)["min_interval"])

    w2 = FakeWS()
    await bot.handle_event(w2, group_event(OWNER, "/冷却"))
    check("冷却查询", "45" in (gtexts(w2)[-1] if gtexts(w2) else ""), gtexts(w2)[-1:])

    w3 = FakeWS()
    await bot.handle_event(w3, group_event(OWNER, "/冷却 默认"))
    check("冷却回默认", abs(bot.persona_for(GID)["min_interval"] - 25) < 1e-9,
          bot.persona_for(GID)["min_interval"])

    r = bot.handle_admin_command("/冷却 60")
    check("私聊改默认冷却", "60" in r and abs(bot.persona_for("")["min_interval"] - 60) < 1e-9, r)
    r = bot.handle_admin_command("/冷却 默认")
    check("私聊冷却回默认", abs(bot.persona_for("")["min_interval"] - 25) < 1e-9, r)

    check("帮助含冷却", "冷却" in bot.handle_admin_command("/帮助")
          and "冷却" in bot.GROUP_HELP)

    w4 = FakeWS()
    await bot.handle_event(w4, group_event(OWNER, "/冷却 0"))
    check("冷却 0 = 不限", bot.persona_for(GID)["min_interval"] == 0.0)


asyncio.run(cooldown_flow())

print("== 18. @ 名字兜底（客户端 atUid=0 时） ==")
bot.self_id = 100000004
bot.self_nickname = "千问"
text, mentioned, _ = bot.extract_content([
    {"type": "at", "data": {"qq": "0", "name": "千问"}},
    {"type": "text", "data": {"text": " 在吗"}}])
check("qq=0 按名字认 @", mentioned is True and "在吗" in text, (text, mentioned))
text2, mentioned2, _ = bot.extract_content([
    {"type": "at", "data": {"qq": "123456", "name": "别人"}},
    {"type": "text", "data": {"text": " 你好"}}])
check("别人的 @ 不误判", mentioned2 is False and "@别人" in text2, (text2, mentioned2))

print("== 19. 视频/文件/语音段 ==")
vt, _vm, _vi = bot.extract_content([
    {"type": "video", "data": {"file": "a.mp4", "url": "/home/node/.config/QQ/x.mp4", "file_size": "123"}},
    {"type": "text", "data": {"text": "看看这个"}}])
check("视频变 [视频]", "[视频]" in vt and "看看这个" in vt, vt)
ft, _fm, _fi = bot.extract_content([{"type": "file", "data": {"file": "demo.zip"}}])
check("文件带名字", "[文件 demo.zip]" in ft, ft)
rt, _rm, _ri = bot.extract_content([{"type": "record", "data": {}}])
check("语音变 [语音]", rt == "[语音]", rt)

print("== 20. 视频进模型（video_url） ==")
mp4_path = os.path.join(tmp, "tiny.mp4")
with open(mp4_path, "wb") as fh:
    fh.write(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 128)
check("extract_videos",
      bot.extract_videos([{"type": "video", "data": {"url": "/home/node/.config/QQ/x.mp4"}}])
      == ["/home/node/.config/QQ/x.mp4"])
uri_v = asyncio.run(bot.fetch_video_data_uri(None, mp4_path))
check("本地视频转 data uri", bool(uri_v) and uri_v.startswith("data:video/mp4;base64,"),
      str(uri_v)[:40])
check("路径映射到挂载点",
      bot.resolve_video_source("/home/node/.config/QQ/nope.mp4") is None)


async def video_reply_flow():
    captured = {}

    async def fake_create(**kwargs):
        captured.update(kwargs)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(
            message=types.SimpleNamespace(content="看完了"))])

    bot.llm.chat.completions.create = fake_create
    ws = FakeWS()
    await bot.decide_and_reply(ws, "group:100000002", ["甲: 看看这个视频"], True, False,
                               bot.persona_for("100000002"), images=None, videos=[mp4_path])
    parts = captured.get("messages", [{}, {}])[1].get("content")
    has_video = isinstance(parts, list) and any(p.get("type") == "video_url" for p in parts)
    check("请求里带 video_url", has_video, str(parts)[:80])
    sys_prompt = captured.get("messages", [{}])[0].get("content", "")
    check("带视频时不再说看不到", "直接看到了视频画面" in sys_prompt, sys_prompt[-40:])
    sent = [m for m in ws.sent if m.get("action") == "send_group_msg"]
    check("视频也能回话", len(sent) == 1, ws.sent)


asyncio.run(video_reply_flow())

print("== 21. HappyWan 视频生成指令 ==")
check("视频生成默认关闭", bot.video_gen_enabled("100000005") is False)
check("视频生成：开", bot.parse_video_gen_command("视频生成：开") == ("toggle", True))
check("开启视频生成", bot.parse_video_gen_command("开启视频生成") == ("toggle", True))
check("关闭视频生成", bot.parse_video_gen_command("关闭视频生成") == ("toggle", False))
check("视频生成想法", bot.parse_video_gen_command("视频生成 一只猫在月球上弹吉他")
      == ("generate", "一只猫在月球上弹吉他"))
check("生成视频想法", bot.parse_video_gen_command("生成视频：海边日落")
      == ("generate", "海边日落"))
check("视频生成空想法", bot.parse_video_gen_command("视频生成") == ("generate", ""))
check("视频提示词固定 qwen4-max", bot.VIDEO_PROMPT_MODEL == "qwen4-max")
check("纯文字模式", bot.video_media_mode(0, 0) == "text")
check("单图做首帧", bot.video_media_mode(1, 0) == "first_frame")
check("多图做参考", bot.video_media_mode(2, 0) == "reference")
check("视频做参考", bot.video_media_mode(0, 1) == "reference")
check("图文混合做参考", bot.video_media_mode(1, 1) == "reference")
check("去掉图片占位符", bot._clean_video_idea("一只猫[图片]") == "一只猫")
check("首帧素材类型", bot.happywan_media_type_plan("first_frame", ["/a.jpg"], [])
      == [("first_frame", "/a.jpg")])
check("参考素材顺序", bot.happywan_media_type_plan(
    "reference", ["/a.jpg", "/b.png"], ["/c.mp4"])
      == [("reference_image", "/a.jpg"), ("reference_image", "/b.png"),
          ("reference_video", "/c.mp4")])
check("角色卡名解析", bot._character_display_name("# 角色记忆 · 角色甲", "x") == "角色甲")
check("人设卡名解析", bot._character_display_name(
    "# 角色乙 · 人设卡（可直接用作机器人 persona / prompt）", "x") == "角色乙")
check("角色卡外观提取", bot._extract_character_appearance(
    "### 外在特征\n- 粉衣簪花\n---\n## 二、其他") == "- 粉衣簪花")
bot.handle_owner_command("100000005", "/视频生成：开")
check("开关写入 override", bot.video_gen_enabled("100000005") is True)
bot.handle_owner_command("100000005", "/关闭视频生成")
check("开关关闭", bot.video_gen_enabled("100000005") is False)

check("图片生成默认关闭", bot.image_gen_enabled("100000005") is False)
check("图片生成：开", bot.parse_image_gen_command("图片生成：开") == ("toggle", True))
check("开启图片生成", bot.parse_image_gen_command("开启图片生成") == ("toggle", True))
check("生成图片想法", bot.parse_image_gen_command("生成图片：海边日落")
      == ("generate", "standard", "海边日落"))
check("图片生成空想法", bot.parse_image_gen_command("图片生成")
      == ("generate", "standard", ""))
check("图片生成 Pro 档", bot.parse_image_gen_command("图片生成 Pro 海边日落")
      == ("generate", "pro", "海边日落"))
check("图片生成 Pro 冒号", bot.parse_image_gen_command("图片生成：Pro：海边日落")
      == ("generate", "pro", "海边日落"))
check("图片编辑想法", bot.parse_image_gen_command("图片编辑 换成海边")
      == ("edit", "standard", "换成海边"))
check("编辑图片想法", bot.parse_image_gen_command("编辑图片：换成雪景")
      == ("edit", "standard", "换成雪景"))
check("图片编辑 Pro 档", bot.parse_image_gen_command("图片编辑 Pro 换成雪景")
      == ("edit", "pro", "换成雪景"))
check("图片编辑空想法", bot.parse_image_gen_command("图片编辑")
      == ("edit", "standard", ""))
check("图片编辑开关别名", bot.parse_image_gen_command("开启图片编辑")
      == ("toggle", True))
check("图片模型两档", bot.QWEN_IMAGE_MODEL == "qwen-image-3.0"
      and bot.QWEN_IMAGE_MODEL_PRO == "qwen-image-3.0-pro")
bot.handle_owner_command("100000005", "/图片生成：开")
check("图片开关写入 override", bot.image_gen_enabled("100000005") is True)
bot.handle_owner_command("100000005", "/关闭图片生成")
check("图片开关关闭", bot.image_gen_enabled("100000005") is False)

vopts, videa, verr = bot.parse_video_generation_options(
    "1080P 30秒 16:9 无音频 一只猫在月球上弹吉他")
check("视频参数解析", verr == "" and videa == "一只猫在月球上弹吉他")
check("视频参数值", vopts == {
    "resolution": "1080P", "duration": 30, "ratio": "16:9", "audio": False})
vopts, videa, verr = bot.parse_video_generation_options(
    "分辨率=720P 时长=自动 比例=9:16 音频=开 一只猫")
check("视频参数标签写法", verr == "" and videa == "一只猫"
      and vopts == {"resolution": "720P", "duration": -1,
                    "ratio": "9:16", "audio": True})
vopts, videa, verr = bot.parse_video_generation_options("分辨率 1080P 一只猫")
check("视频参数空格写法", verr == "" and videa == "一只猫"
      and vopts["resolution"] == "1080P")
vopts, videa, verr = bot.parse_video_generation_options("自动 一只猫")
check("视频自动时长写法", verr == "" and videa == "一只猫"
      and vopts["duration"] == -1)
vopts, videa, verr = bot.parse_video_generation_options("16：9 一只猫")
check("视频全角比例", verr == "" and vopts["ratio"] == "16:9"
      and videa == "一只猫")
_, _, verr = bot.parse_video_generation_options("分辨率=1440P 一只猫")
check("视频分辨率错误提示", bool(verr))
_, _, verr = bot.parse_video_generation_options("60秒 一只猫")
check("视频时长错误提示", bool(verr))
_, _, verr = bot.parse_video_generation_options("音频=跟随 一只猫")
check("视频音频错误提示", bool(verr))
vopts, videa, verr = bot.parse_video_generation_options("30秒的猫在跑")
check("视频参数不吞想法数字", not verr and videa == "30秒的猫在跑"
      and vopts == bot.video_options_defaults())
check("视频参数描述", bot.describe_video_options(
    {"resolution": "1080P", "duration": -1, "ratio": "9:16", "audio": False})
      == "1080P、自动时长、比例 9:16、无音频")
params = bot.happywan_request_parameters(
    "reference", {"resolution": "1080P", "duration": 30, "ratio": "16:9",
                  "audio": False})
check("视频请求参数", params["reference_task_type"] == "reference"
      and params["resolution"] == "1080P" and params["duration"] == 30
      and params["ratio"] == "16:9" and params["audio"] is False)

iopts, iidea, ierr = bot.parse_image_generation_options("1536x1024 一只猫")
check("图片尺寸解析", ierr == "" and iidea == "一只猫"
      and iopts["size"] == "1536x1024")
iopts, iidea, ierr = bot.parse_image_generation_options("2K 一只猫")
check("图片 2K 尺寸", ierr == "" and iopts["size"] == "2048x2048")
iopts, iidea, ierr = bot.parse_image_generation_options("尺寸=1K 一只猫")
check("图片 1K 标签尺寸", ierr == "" and iopts["size"] == "1024x1024"
      and iidea == "一只猫")
iopts, iidea, ierr = bot.parse_image_generation_options("尺寸 1536x1024 一只猫")
check("图片尺寸空格写法", ierr == "" and iopts["size"] == "1536x1024")
_, _, ierr = bot.parse_image_generation_options("尺寸=100x100 一只猫")
check("图片尺寸范围错误提示", bool(ierr))
iopts, iidea, ierr = bot.parse_image_generation_options("1024x1024像素的图")
check("图片尺寸不吞想法", not ierr and iidea == "1024x1024像素的图"
      and iopts == bot.image_options_defaults())
check("图片 Pro 带尺寸", bot.parse_image_gen_command("图片生成 Pro 2K 一只猫")
      == ("generate", "pro", "2K 一只猫"))

check("语音生成默认关闭", bot.voice_gen_enabled("100000005") is False)
check("语音生成：开", bot.parse_voice_gen_command("语音生成：开") == ("toggle", True))
check("开启语音合成", bot.parse_voice_gen_command("开启语音合成") == ("toggle", True))
check("语音生成默认 Flash 档",
      bot.parse_voice_gen_command("语音生成 你好") == ("generate", "flash", "你好"))
check("语音生成 Plus 档",
      bot.parse_voice_gen_command("语音生成 Plus 你好")
      == ("generate", "plus", "你好"))
check("语音生成 Plus 冒号",
      bot.parse_voice_gen_command("语音生成：Plus：你好")
      == ("generate", "plus", "你好"))
check("语音生成别名",
      bot.parse_voice_gen_command("生成语音 你好") == ("generate", "flash", "你好"))
check("语音生成空文本", bot.parse_voice_gen_command("语音生成")
      == ("generate", "flash", ""))
check("语音模型两档",
      bot.QWEN_TTS_MODEL_FLASH == "qwen-audio-3.0-tts-flash"
      and bot.QWEN_TTS_MODEL_PLUS == "qwen-audio-3.0-tts-plus")
bot.handle_owner_command("100000005", "/语音生成：开")
check("语音开关写入 override", bot.voice_gen_enabled("100000005") is True)
bot.handle_owner_command("100000005", "/关闭语音生成")
check("语音开关关闭", bot.voice_gen_enabled("100000005") is False)

print("== 生成提示词带上群聊和人设 ==")
bot.histories["group:100000006"] = [
    "甲: 刚才说的雪夜场景里，桥边的灯笼还亮着",
    "角色乙: 我披着青布斗篷，站在桥头等雪停",
]
grounding = bot.build_generation_grounding(
    "100000006",
    {"name": "角色甲", "prompt": "你是角色甲。只输出你要说的那句话。"},
    "参考刚才的雪夜场景，画角色乙站在桥边",
    nickname="甲",
)
check("生成上下文带群聊", "灯笼还亮着" in grounding["chat"]
      and "青布斗篷" in grounding["chat"])
check("生成上下文带当前人设", "只输出你要说的那句话" in grounding["persona_prompt"])
check("生成上下文带当前/相关角色卡",
      "青玉簪" in grounding["character_block"]
      and "角色乙" in grounding["character_block"]
      and "青布斗篷" in grounding["character_block"])
prompt_user = bot.format_generation_grounding(
    grounding, "参考刚才的雪夜场景，画角色乙站在桥边")
check("提示词用户消息带群聊和人设",
      "灯笼还亮着" in prompt_user and "只输出你要说的那句话" in prompt_user
      and "甲：" in prompt_user)


async def _capture_generation_prompts():
    captured = []

    async def fake_create(**kwargs):
        captured.append(kwargs)
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(
                message=types.SimpleNamespace(content="一个测试画面提示词"))])

    original = bot.llm.chat.completions.create
    bot.llm.chat.completions.create = fake_create
    try:
        await bot.optimize_image_prompt(
            "参考刚才的雪夜场景，画角色乙站在桥边", grounding=grounding)
        await bot.optimize_video_prompt(
            {"name": "角色甲", "prompt": "只输出你要说的那句话"},
            "参考刚才的雪夜场景，画角色乙站在桥边", grounding=grounding)
    finally:
        bot.llm.chat.completions.create = original
    return captured


captured_prompts = asyncio.run(_capture_generation_prompts())
image_messages = captured_prompts[0]["messages"] if captured_prompts else []
video_messages = captured_prompts[1]["messages"] if len(captured_prompts) > 1 else []
check("图片优化请求带背景",
      len(image_messages) == 2
      and "相关角色资料" in image_messages[0]["content"]
      and "青布斗篷" in image_messages[0]["content"]
      and "灯笼还亮着" in image_messages[1]["content"]
      and "只输出你要说的那句话" in image_messages[1]["content"])
check("视频优化请求带背景",
      len(video_messages) == 2
      and "相关角色资料" in video_messages[0]["content"]
      and "青布斗篷" in video_messages[0]["content"]
      and "灯笼还亮着" in video_messages[1]["content"]
      and "只输出你要说的那句话" in video_messages[1]["content"])

print()
if FAILS:
    print(f"FAILED {len(FAILS)}: {FAILS}")
    sys.exit(1)
print("ALL CHECKS PASSED")
