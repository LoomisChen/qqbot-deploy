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
aiohttp.ClientSession = object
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

os.environ.update({
    "DATA_DIR": data_dir,
    "PERSONAS_FILE": personas_file,
    "PERSONA_DIR": persona_dir,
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
help_text = bot.handle_admin_command("帮助")
check("帮助含群指令", "群 <群号>" in help_text and "管理通道" in help_text)
check("帮助含跑任务", "跑 <任务>" in help_text)
status = bot.handle_admin_command("状态")
check("状态含主人", bot.owner_id() in status)
check("状态含默认人设", "千问" in status)
check("状态含人格库", "角色甲" in status)

print("== 2. 默认人格写入 + 分层 ==")
reply = bot.handle_admin_command("人格：默认改成这个说明了，群聊里就这么说话")
check("确认文案", "默认人设已更新" in reply, reply)
check("默认层生效", "群聊里就这么说话" in bot.persona_for("")["prompt"])
check("群继承默认层", "群聊里就这么说话" in bot.persona_for("100000001")["prompt"])

print("== 3. 单群覆盖优先 ==")
bot.handle_admin_command("群 100000001 人格：这个群专用的人设，别处不要用")
check("群覆盖生效", "这个群专用" in bot.persona_for("100000001")["prompt"])
check("别群不受影响", "这个群专用" not in bot.persona_for("999999")["prompt"])
check("默认层不变", "群聊里就这么说话" in bot.persona_for("")["prompt"])

print("== 4. 群静音 / 活跃 ==")
bot.handle_admin_command("群 100000001 闭嘴")
check("群静音", bot.persona_for("100000001")["reply_prob"] == 0.0)
bot.handle_admin_command("群 100000001 活跃点")
check("群活跃", abs(bot.persona_for("100000001")["reply_prob"] - 0.35) < 1e-9)

print("== 5. 人格库切换（默认） ==")
reply = bot.handle_admin_command("切换人格：角色甲")
check("切换确认", "角色甲" in reply, reply)
check("默认人设换成角色甲", bot.persona_for("")["name"] == "角色甲")
check("提示词来自人格库", "冷淡" in bot.persona_for("")["prompt"])
check("群里专用覆盖仍优先", bot.persona_for("100000001")["name"] == "角色甲")
check("群自有 prompt 仍在", "这个群专用" in bot.persona_for("100000001")["prompt"])

print("== 5b. 切换人格：长描述 / 错名字 ==")
reply = bot.handle_admin_command("切换人格：你是一个嘴硬心软的管家，说话不超过二十个字")
check("长描述当人设", "人设已按这句描述更新" in reply, reply)
check("描述已生效", "嘴硬心软" in bot.persona_for("")["prompt"])
reply = bot.handle_admin_command("群 100000001 切换人格：千千")
check("短错名被点名", "人格库里没有" in reply, reply)

print("== 6. 联网总开关压过人设 search=false ==")
check("初始联网=关", bot.search_enabled(bot.persona_for("")) is False)
reply = bot.handle_admin_command("联网 开")
check("开确认", "联网总开关：开" in reply, reply)
check("人设 false 也放开", bot.search_enabled(bot.persona_for("")) is True)
check("wants_web 跟随", bot.wants_web("随便聊聊", True, bot.persona_for("")) is True)
reply = bot.handle_admin_command("联网 跟随")
check("跟随回人设", bot.search_enabled(bot.persona_for("")) is False, reply)

print("== 7. 看图开关 ==")
check("初始看图=开", bot.vision_enabled() is True)
bot.handle_admin_command("看图 关")
check("关掉看图", bot.vision_enabled() is False)
bot.handle_admin_command("看图 跟随")
check("回到环境变量", bot.vision_enabled() is True)

print("== 8. 改名 / 重置 ==")
bot.handle_admin_command("改名：小千")
check("改名生效", bot.persona_for("")["name"] == "小千")
reply = bot.handle_admin_command("重置")
check("重置确认", "千问" in reply, reply)
check("回到 personas.json", bot.persona_for("")["name"] == "千问")
check("默认覆盖已清空", "default" not in overrides())

print("== 9. 未知输入不外泄人设 ==")
reply = bot.handle_admin_command("今天天气不错啊")
check("未知有兜底", "帮助" in reply, reply)
reply = bot.handle_admin_command("/help")
check("斜杠帮助", "管理通道" in reply, reply)

print("== 10. 群列表 / 单群状态 ==")
reply = bot.handle_admin_command("群 100000001")
check("群状态含群号", "100000001" in reply and "插话" in reply)
reply = bot.handle_admin_command("群列表")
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
    await bot.handle_admin_private(ws, bot.owner_id(), "状态", [])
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
a = bot.handle_admin_command("跑 看一下 qqbot-group 最近 10 行日志")
check("跑 -> AgentAction", isinstance(a, bot.AgentAction) and a.kind == "run"
      and a.arg.startswith("看一下"), a)
a = bot.handle_admin_command("继续 再查一次")
check("继续 -> continue", isinstance(a, bot.AgentAction) and a.kind == "continue", a)
check("任务 -> list", getattr(bot.handle_admin_command("任务"), "kind", None) == "list")
r = bot.handle_admin_command("结果 r3")
check("结果 r3", getattr(r, "kind", None) == "result" and r.arg == "r3", r)
check("停 r3", getattr(bot.handle_admin_command("停 r3"), "kind", None) == "stop")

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
check("加群指令", getattr(bot.handle_admin_command("加群 123456789"), "kind", None) == "join")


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

    # 4) 手动「加群 <群号>」
    RPC_CALLS.clear()
    w4 = FakeWS()
    bot.CURRENT_WS = w4
    await bot.handle_admin_private(w4, OWNER, "加群 444555666", [])
    check("手动加群", any(c[1].get("args", [{}])[0].get("groupCode") == "444555666"
                         for c in RPC_CALLS if c[1].get("method") == "joinGroup"), RPC_CALLS)


asyncio.run(invite_flow())

print()
if FAILS:
    print(f"FAILED {len(FAILS)}: {FAILS}")
    sys.exit(1)
print("ALL CHECKS PASSED")
