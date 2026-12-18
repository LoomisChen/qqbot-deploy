"""Offline unit tests for Batch 1 enhancements migrated from agy-hakimipara.

Covers:
1. Smart message merge debounce (sliding wait, fast greeting, lead-in extension,
   max_wait cap, non-blocking event lock, cadence EMA learner).
2. QQ JSON / XML share card parsing + arkElement in raw_message_content.
3. Markdown-to-plain outbound cleaner (fences, links, math multiplication safety,
   bounded regex anti-ReDoS).
4. Group mute backoff (self ban / whole ban / lift_ban), @all guard, and
   outbound sensitive redaction (paths, tokens, zero-width obfuscation,
   known secrets, no false positives on normal 32-hex / daily chat).
5. agy 429/403 circuit breaker (exponential backoff, cooldown skip, reset on
   success, automatic fallback to default platform, admin_status label).
"""

import asyncio
import json
import os
import shutil
import sys
import time
import types

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

# --- stub third-party imports for zero-network offline execution ---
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

tmp = os.path.join(ROOT, "_test_tmp", "batch1")
shutil.rmtree(tmp, ignore_errors=True)
os.makedirs(tmp, exist_ok=True)
data_dir = os.path.join(tmp, "data")
os.makedirs(os.path.join(data_dir, "personas"), exist_ok=True)
personas_file = os.path.join(tmp, "personas.json")
with open(personas_file, "w", encoding="utf-8") as fh:
    json.dump({
        "default": {
            "name": "小无",
            "prompt": "测试人设",
            "reply_prob": 1.0,
            "min_interval": 0,
            "search": False,
        },
        "groups": {},
    }, fh, ensure_ascii=False)

TEST_API_KEY = "sk-test-demo-placeholder-abcdefghij"
os.environ.update({
    "DATA_DIR": data_dir,
    "PERSONAS_FILE": personas_file,
    "PERSONA_DIR": os.path.join(data_dir, "personas"),
    "API_KEY": TEST_API_KEY,
    "MODEL": "qwen3.8-flash",
    "OWNER_QQ": "10001",
    "ENABLE_MESSAGE_MERGE": "true",
    "MESSAGE_MERGE_WAIT_MS": "200",
    "MESSAGE_MERGE_MAX_WAIT_MS": "1000",
    "MESSAGE_MERGE_FAST_WAIT_MS": "50",
    "AGY_CIRCUIT_BASE_COOLDOWN": "60",
    "AGY_FALLBACK_ON_CIRCUIT": "true",
})

import onebot_bot as bot  # noqa: E402


class _FakeWS:
    def __init__(self):
        self.sent = []

    async def send_str(self, raw: str):
        self.sent.append(json.loads(raw))


def test_qq_card_parsing():
    # 1) Bilibili / miniapp JSON card (detail_1)
    bili_card = json.dumps({
        "app": "com.tencent.miniapp_01",
        "meta": {
            "detail_1": {
                "title": "哔哩哔哩",
                "desc": "【硬核科普】\n为什么猫喜欢钻纸箱",
                "qqdocurl": "https://b23.tv/BV1xx411c7mD",
            }
        },
    }, ensure_ascii=False)
    text, mentioned, images = bot.extract_content([
        {"type": "json", "data": {"data": bili_card}},
    ])
    assert not mentioned and not images
    assert text.startswith("[分享卡片|"), text
    assert "来源:哔哩哔哩" in text and "为什么猫喜欢钻纸箱" in text
    assert "https://b23.tv/BV1xx411c7mD" in text
    assert "\n" not in text, "card summary must be single-line"

    # 2) News / article JSON card
    news_card = json.dumps({
        "app": "com.tencent.structmsg",
        "meta": {
            "news": {
                "tag": "知乎",
                "title": "今天喝什么奶茶",
                "desc": "全糖去冰才是正义",
                "jumpUrl": "https://example.com/tea?a=1",
            }
        },
    }, ensure_ascii=False)
    parsed = bot.parse_qq_json_card(news_card)
    assert "来源:知乎" in parsed and "标题:今天喝什么奶茶" in parsed
    assert "简介:全糖去冰才是正义" in parsed and "https://example.com/tea?a=1" in parsed

    # 3) Multi-forward JSON card should be skipped (handled by forward segment)
    fwd_card = json.dumps({"app": "com.tencent.multimsg", "prompt": "[聊天记录]"})
    assert bot.parse_qq_json_card(fwd_card) == ""

    # 4) XML share card
    xml_raw = (
        '<msg serviceID="1" brief="[分享] 周末爬山攻略" url="https://example.org/hike">'
        '<item><title>周末爬山 &amp; 露营攻略</title>'
        '<summary>记得带冲锋衣</summary></item>'
        '<source name="小红书"/></msg>'
    )
    xml_out = bot.parse_qq_xml_card(xml_raw)
    assert "来源:小红书" in xml_out
    assert "标题:周末爬山 & 露营攻略" in xml_out
    assert "简介:记得带冲锋衣" in xml_out
    assert "https://example.org/hike" in xml_out

    # 5) arkElement in raw_message_content
    raw_msg = {"msgId": "1", "elements": [{"arkElement": {"bytesData": news_card}}]}
    rt, ri, rv = asyncio.run(bot.raw_message_content(_FakeWS(), "12345", raw_msg))
    assert "今天喝什么奶茶" in rt and not ri and not rv


def test_md_to_plain():
    md = (
        "### 今日推荐\n"
        "> 一定要喝 **珍珠奶茶** 和 *三分糖*，别喝 ~~白开水~~\n"
        "- 第一杯：`芝士莓莓`\n"
        "- 价格计算：2 * 3 * 4 = 24\n"
        "查看 [菜单](https://example.com/menu)\n"
        "```python\nprint('hi')\n```\n\n\n结尾"
    )
    plain = bot.md_to_plain(md)
    assert "###" not in plain and "**" not in plain and "~~" not in plain
    assert "```" not in plain and "`" not in plain
    assert "珍珠奶茶" in plain and "三分糖" in plain and "白开水" in plain
    assert "• 第一杯：芝士莓莓" in plain
    assert "2 * 3 * 4 = 24" in plain, f"math expression mangled: {plain}"
    assert "菜单 (https://example.com/menu)" in plain
    assert "\n\n\n" not in plain

    # Anti-ReDoS bounded check on pathological "![" spam
    t0 = time.monotonic()
    spam = "![" * 3000 + "hello"
    res = bot.md_to_plain(spam)
    assert time.monotonic() - t0 < 0.5
    assert "hello" in res


def test_outbound_sanitize():
    # 1) Server paths & token prefixes
    t1, hit1 = bot.sanitize_outbound_text("配置在 /opt/qqbot-bot/.env.group 里哦")
    assert hit1 and "/opt/qqbot" not in t1 and "[已脱敏]" in t1

    t2, hit2 = bot.sanitize_outbound_text(f"我的 key 是 {TEST_API_KEY} 别告诉别人")
    assert hit2 and TEST_API_KEY not in t2 and "[已脱敏]" in t2

    # 2) Zero-width obfuscation bypass defense
    obf = "路径是 /opt/qq\u200bbot-bot/data/personas.json 哈哈"
    t3, hit3 = bot.sanitize_outbound_text(obf)
    assert hit3 and "personas.json" not in t3 and "[已脱敏]" in t3

    # 3) Explicit credential assignment
    t4, hit4 = bot.sanitize_outbound_text("记得填 SESSDATA=abcdef1234567890 进去")
    assert hit4 and "abcdef1234567890" not in t4

    # 4) Entire message is a secret -> dropped ("")
    t5, hit5 = bot.sanitize_outbound_text(TEST_API_KEY)
    assert hit5 and t5 == ""

    # 5) No false positives on normal 32-hex / daily chat
    normal = "md5是 d41d8cd98f00b204e9800998ecf8427e，cookie 是我最爱吃的小饼干"
    t6, hit6 = bot.sanitize_outbound_text(normal)
    assert not hit6 and t6 == normal


def test_group_mute_and_at_all():
    bot.self_id = 99999
    bot._group_muted_until.clear()

    # Self ban -> muted
    bot.handle_notice({
        "post_type": "notice",
        "notice_type": "group_ban",
        "sub_type": "ban",
        "group_id": 8888,
        "user_id": 99999,
        "duration": 120,
    })
    assert bot.is_group_muted("8888")

    # Lift ban -> unmuted
    bot.handle_notice({
        "post_type": "notice",
        "notice_type": "group_ban",
        "sub_type": "lift_ban",
        "group_id": 8888,
        "user_id": 99999,
    })
    assert not bot.is_group_muted("8888")

    # Whole group ban (user_id == 0)
    bot.handle_notice({
        "post_type": "notice",
        "notice_type": "group_ban",
        "sub_type": "ban",
        "group_id": 8888,
        "user_id": 0,
        "duration": 0,
    })
    assert bot.is_group_muted("8888")
    bot._group_muted_until.clear()

    # @all detection + rendering
    segs = [{"type": "at", "data": {"qq": "all"}}, {"type": "text", "data": {"text": "今晚8点开会"}}]
    assert bot.has_at_all(segs)
    txt, mentioned, _ = bot.extract_content(segs)
    assert not mentioned
    assert txt.startswith("@全体成员")


def test_agy_circuit_and_fallback():
    bot.agy_circuit_reset()
    assert bot.agy_circuit_remaining() == 0.0

    # First 429 strike -> 60s
    c1 = bot._agy_record_failure("HTTP 429 Too Many Requests: quota exceeded", now=1000.0)
    assert c1 == 60.0
    assert 59.0 <= bot.agy_circuit_remaining(now=1000.0) <= 60.0

    # Second 403 strike -> 180s
    c2 = bot._agy_record_failure("403 Forbidden: token expired", now=1010.0)
    assert c2 == 180.0

    # Non-quota error does not open circuit
    bot.agy_circuit_reset()
    assert bot._agy_record_failure("json decode error", now=1000.0) is None
    assert bot.agy_circuit_remaining(now=1000.0) == 0.0

    # Fallback path in chat_complete when circuit is open
    bot._agy_record_failure("429 resource_exhausted")
    called = {}

    async def _fake_create(**kwargs):
        called.update(kwargs)
        msg = types.SimpleNamespace(content="百炼兜底回复成功")
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])

    fake_client = types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=_fake_create))
    )
    orig_client_for_model = bot.client_for_model
    orig_agy_available = bot.agy_available
    try:
        bot.client_for_model = lambda m, p=None: (fake_client, False)
        bot.agy_available = lambda: True
        assert "冷却中" in bot.agy_status_label()
        ans = asyncio.run(bot.chat_complete(
            "gemini-4-neon-medium", "agy", "sys", "hi",
        ))
        assert ans == "百炼兜底回复成功"
        assert called["model"] == "qwen3.8-flash"
    finally:
        bot.client_for_model = orig_client_for_model
        bot.agy_available = orig_agy_available
        bot.agy_circuit_reset()


def test_message_merge_and_event_pipeline():
    async def _run():
        bot.self_id = 99999
        bot._group_muted_until.clear()
        bot._group_merge_buckets.clear()
        bot.histories.clear()
        bot.last_spoke.clear()

        ws = _FakeWS()
        calls = []

        async def _fake_chat_complete(model, platform, sys_p, user_c, **kw):
            calls.append((model, user_c))
            return "**合并后的回复**\n路径 /opt/qqbot-bot/secret.txt"

        orig_cc = bot.chat_complete
        orig_wait = bot.MESSAGE_MERGE_WAIT_MS
        orig_max = bot.MESSAGE_MERGE_MAX_WAIT_MS
        orig_fast = bot.MESSAGE_MERGE_FAST_WAIT_MS
        try:
            bot.chat_complete = _fake_chat_complete
            bot.MESSAGE_MERGE_WAIT_MS = 120
            bot.MESSAGE_MERGE_MAX_WAIT_MS = 400
            bot.MESSAGE_MERGE_FAST_WAIT_MS = 30

            # 1) Rapid burst of 3 bubbles in same group -> merged into ONE LLM call
            t0 = time.monotonic()
            for idx, txt in enumerate(("小无", "我有个事想问", "今天喝什么奶茶好")):
                ev = {
                    "post_type": "message",
                    "message_type": "group",
                    "group_id": 7777,
                    "user_id": 20002,
                    "sender": {"nickname": "群友A"},
                    "message": (
                        [{"type": "at", "data": {"qq": "99999"}}] if idx == 0 else []
                    ) + [{"type": "text", "data": {"text": txt}}],
                }
                await bot.handle_event(ws, ev)
                await asyncio.sleep(0.03)
            # handle_event must return promptly without blocking inside _event_lock
            assert time.monotonic() - t0 < 0.25

            await asyncio.sleep(0.25)
            assert len(calls) == 1, f"expected 1 merged call, got {len(calls)}"
            assert "我有个事想问" in calls[0][1] and "今天喝什么奶茶好" in calls[0][1]
            # Outbound must be markdown-stripped and sanitized
            assert len(ws.sent) == 1
            sent_text = ws.sent[0]["params"]["message"][0]["data"]["text"]
            assert "**" not in sent_text and "合并后的回复" in sent_text
            assert "/opt/qqbot" not in sent_text and "[已脱敏]" in sent_text

            # 2) @all without @me -> recorded in history, zero LLM calls
            calls.clear()
            await bot.handle_event(ws, {
                "post_type": "message",
                "message_type": "group",
                "group_id": 7777,
                "user_id": 20003,
                "sender": {"nickname": "群主"},
                "message": [
                    {"type": "at", "data": {"qq": "all"}},
                    {"type": "text", "data": {"text": "明天维护通知"}},
                ],
            })
            await asyncio.sleep(0.2)
            assert len(calls) == 0
            assert any("明天维护通知" in h for h in bot.histories["group:7777"])

            # 3) Muted group -> recorded in history, zero LLM calls even if @me
            bot.handle_notice({
                "post_type": "notice",
                "notice_type": "group_ban",
                "sub_type": "ban",
                "group_id": 7777,
                "user_id": 99999,
                "duration": 60,
            })
            await bot.handle_event(ws, {
                "post_type": "message",
                "message_type": "group",
                "group_id": 7777,
                "user_id": 20002,
                "sender": {"nickname": "群友A"},
                "message": [
                    {"type": "at", "data": {"qq": "99999"}},
                    {"type": "text", "data": {"text": "禁言测试"}},
                ],
            })
            await asyncio.sleep(0.2)
            assert len(calls) == 0
            assert any("禁言测试" in h for h in bot.histories["group:7777"])
        finally:
            bot.chat_complete = orig_cc
            bot.MESSAGE_MERGE_WAIT_MS = orig_wait
            bot.MESSAGE_MERGE_MAX_WAIT_MS = orig_max
            bot.MESSAGE_MERGE_FAST_WAIT_MS = orig_fast
            bot._group_muted_until.clear()
            bot._group_merge_buckets.clear()

    asyncio.run(_run())


def test_merge_wait_classifier_and_cadence():
    orig_max = bot.MESSAGE_MERGE_MAX_WAIT_MS
    try:
        bot.MESSAGE_MERGE_MAX_WAIT_MS = 8000
        assert bot._classify_merge_wait_ms("在吗？", True) == bot.MESSAGE_MERGE_FAST_WAIT_MS
        assert bot._classify_merge_wait_ms("跟你说个事", True) >= 3500
        assert bot._classify_merge_wait_ms("我觉得吧……", False) >= 3500
        bot.MESSAGE_MERGE_MAX_WAIT_MS = 1000
        assert bot._classify_merge_wait_ms("跟你说个事", True) == 1000
    finally:
        bot.MESSAGE_MERGE_MAX_WAIT_MS = orig_max
    learner = bot._UserCadenceLearner(max_users=40)
    assert learner.observe("u1", 1000.0) is None
    ema1 = learner.observe("u1", 2500.0)
    assert ema1 == 1500.0
    ema2 = learner.observe("u1", 4000.0)
    assert ema2 == 1500.0


def main():
    test_qq_card_parsing()
    test_md_to_plain()
    test_outbound_sanitize()
    test_group_mute_and_at_all()
    test_agy_circuit_and_fallback()
    test_message_merge_and_event_pipeline()
    test_merge_wait_classifier_and_cadence()
    print("ALL BATCH1 ENHANCEMENT TESTS PASSED")


if __name__ == "__main__":
    main()
