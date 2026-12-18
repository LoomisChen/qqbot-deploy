"""Offline unit & integration tests for P0 (Bilibili digest) & P1 modules.

Tests run completely offline without network or real QQ gateway:
1. bili_vision: WBI signing, subtitle compression, target parsing, digest formatting,
   and end-to-end Bilibili digest injection in handle_event (zero 360p MP4 download).
2. memory_engine: tokenizer, chitchat gate, BM25 ranking, Chinese time-window parsing,
   SQLite group episodes, 20-minute dedup, self-facts + opposite reversal, promises,
   and hot-reloaded JSON + Markdown Lorebook.
3. social_engine: local sticker scanning, single-line sanitization, `[贴图:标签]`
   extraction & outbound image sending, per-group slang & style <=220 char budget,
   6-tier affection with high-affection damping, banter shield, daily cap & lock.
4. Owner commands: 黑话 / 风格 / 好感榜 / 设好感 / 锁定好感 / 世界书 / 记忆状态 / 表情包列表.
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

# --- stub aiohttp / openai ---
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

tmp = os.path.join(ROOT, "_test_tmp", "p0p1")
shutil.rmtree(tmp, ignore_errors=True)
os.makedirs(tmp, exist_ok=True)
data_dir = os.path.join(tmp, "data")
os.makedirs(os.path.join(data_dir, "personas"), exist_ok=True)
os.makedirs(os.path.join(data_dir, "lorebooks"), exist_ok=True)
os.makedirs(os.path.join(data_dir, "stickers"), exist_ok=True)
personas_file = os.path.join(tmp, "personas.json")
with open(personas_file, "w", encoding="utf-8") as fh:
    json.dump({
        "default": {
            "name": "小无",
            "prompt": "我是测试群友小无。",
            "reply_prob": 1.0,
            "min_interval": 0,
            "search": False,
        },
        "groups": {},
    }, fh, ensure_ascii=False)

os.environ.update({
    "DATA_DIR": data_dir,
    "PERSONAS_FILE": personas_file,
    "PERSONA_DIR": os.path.join(data_dir, "personas"),
    "LOREBOOK_DIR": os.path.join(data_dir, "lorebooks"),
    "STICKER_DIR": os.path.join(data_dir, "stickers"),
    "MEMORY_DB_FILE": os.path.join(data_dir, "qian_memory.db"),
    "GROUP_SOCIAL_FILE": os.path.join(data_dir, "group_social.json"),
    "API_KEY": "sk-test-placeholder-abcdefg",
    "MODEL": "qwen3.8-flash",
    "OWNER_QQ": "10001",
    "ENABLE_MESSAGE_MERGE": "false",
})

import onebot_bot as bot  # noqa: E402
from modules import bili_vision  # noqa: E402
from modules.memory_engine import (  # noqa: E402
    MemoryEngine,
    bm25_rank,
    extract_self_facts_from_reply,
    parse_episode_time_window,
    passes_memory_query_gate,
    tokenize_multilingual,
)
from modules.social_engine import (  # noqa: E402
    AffectionEngine,
    GroupSlangStyleStore,
    StickerLibrary,
)


class _FakeWS:
    def __init__(self):
        self.sent = []

    async def send_str(self, raw: str):
        self.sent.append(json.loads(raw))


def test_bili_vision_units():
    # WBI mixin key & signature
    img_k = "7cd084941338484aae1ad9425b84077c"
    sub_k = "4932caff0ff746eab6f01bf08b70ac45"
    mk = bili_vision.compute_mixin_key(img_k, sub_k)
    assert len(mk) == 32
    signed = bili_vision.sign_wbi_params({"bvid": "BV1xx411c7mD", "cid": 12345}, mk, wts=1700000000)
    assert signed["wts"] == "1700000000" and len(signed["w_rid"]) == 32

    # Subtitle uniform compression
    cues = [{"content": f"第{i}句台词讲解知识点"} for i in range(200)]
    comp = bili_vision.compress_subtitle_lines(cues, max_chars=400)
    assert len(comp) <= 400
    assert "第0句" in comp and "第199句" in comp

    # Digest formatting
    digest = {
        "bvid": "BV1xx411c7mD",
        "title": "为什么猫咪喜欢纸箱",
        "owner": "科普君",
        "tname": "动物圈",
        "duration": "5:12",
        "view": "12.3万",
        "like": "8500",
        "danmaku": "420",
        "desc": "一期关于猫咪行为学的趣味科普。",
        "subtitle": "猫咪喜欢纸箱主要是为了安全感 / 还可以保温",
        "hot_comments": ["路人甲(520赞): 我家猫已经钻进快递盒了"],
        "visual_url": "https://i0.hdslb.com/bfs/videoshot/demo.jpg",
        "visual_kind": "sprite",
    }
    block = bili_vision.format_bili_context(digest)
    assert "为什么猫咪喜欢纸箱" in block and "安全感" in block and "分镜拼图" in block


def test_memory_bm25_episodes_selffacts_lorebook():
    assert not passes_memory_query_gate("哈哈哈")
    assert not passes_memory_query_gate("在吗")
    assert passes_memory_query_gate("昨天聊的京都拉面馆叫什么")

    toks = tokenize_multilingual("京都拉面馆 Python3 教程")
    assert "京都" in toks and "拉面" in toks and "python3" in toks

    ranked = bm25_rank(
        tokenize_multilingual("京都拉面"),
        [
            ("d1", tokenize_multilingual("今天天气不错适合喝奶茶")),
            ("d2", tokenize_multilingual("上次去京都吃了一家超香的豚骨拉面")),
        ],
    )
    assert ranked and ranked[0][0] == "d2"

    # Time window parsing
    now = 1760000000.0
    w = parse_episode_time_window("昨天晚上聊了啥", now=now)
    assert w is not None and w[1] > w[0]

    # SQLite episodes + recall
    mem = MemoryEngine(os.path.join(tmp, "mem_unit.db"), os.path.join(data_dir, "lorebooks"))
    old_ts = now - 600.0
    mem.record_group_message("group:100", "张三", "我强烈推荐下周去京都吃一家叫一兰的拉面", now=old_ts)
    hits = mem.recall_group_episodes("group:100", "还记得之前谁推荐的京都拉面吗", now=now)
    assert len(hits) == 1 and "京都" in hits[0]

    # Self-facts capture & opposite reversal
    f1 = extract_self_facts_from_reply("我最爱喝三分糖珍珠奶茶！如果明天下雨我就睡觉。")
    assert ("like", "三分糖珍珠奶茶") in f1
    mem.observe_bot_reply("group:100", "小无", "我最喜欢香菜。我答应明天给大家分享歌单。", now=now)
    assert any("喜欢：香菜" in s for s in mem.list_self_facts("小无"))
    assert len(mem.list_open_promises("group:100", "小无")) == 1
    # Reversal: dislike overrides like
    mem.observe_bot_reply("group:100", "小无", "其实我讨厌吃香菜。歌单搞定了！", now=now + 10)
    facts_after = mem.list_self_facts("小无")
    assert any("讨厌：香菜" in s for s in facts_after)
    assert not any("喜欢：香菜" in s for s in facts_after)
    assert len(mem.list_open_promises("group:100", "小无")) == 0

    # Lorebook (.md + .json hot reload)
    md_path = os.path.join(data_dir, "lorebooks", "小无.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("# 世界书\n\n## 霓虹茶馆\n关键词：奶茶店, 霓虹茶馆\n城南巷口的老字号奶茶铺，招牌是芋泥波波。\n")
    matched = mem.lorebook.match("小无", "今晚去霓虹茶馆买杯喝的吧")
    assert len(matched) == 1 and "芋泥波波" in matched[0]["content"]
    mem.lorebook.add_entry("global", ["暗月令"], "传闻中的青铜令牌。")
    matched2 = mem.lorebook.match("小无", "你见过暗月令吗")
    assert len(matched2) == 1 and "青铜令牌" in matched2[0]["content"]
    mem.close()


def test_social_stickers_slang_affection():
    # 1) Stickers
    stk_dir = os.path.join(data_dir, "stickers")
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    with open(os.path.join(stk_dir, "01_翻白眼_🙄.png"), "wb") as fh:
        fh.write(png_bytes)
    with open(os.path.join(stk_dir, "02_喝奶茶.png"), "wb") as fh:
        fh.write(png_bytes)
    lib = StickerLibrary(stk_dir)
    assert lib.count() == 2
    assert "翻白眼" in lib.build_prompt_hint()
    clean, matched = lib.extract_sticker_from_reply("懒得理你啦 [贴图:翻白眼]")
    assert clean == "懒得理你啦" and matched is not None and matched["label"] == "翻白眼"

    # 2) Slang & Style strict length cap
    store = GroupSlangStyleStore(os.path.join(tmp, "social_unit.json"))
    store.add_slang("5001", "摸鱼王", "指群里上班最爱水群的人")
    store.add_style("5001", "起哄时", "跟着刷+1和好耶")
    blk = store.build_prompt_block("5001")
    assert "摸鱼王" in blk and "起哄时→跟着刷+1和好耶" in blk
    assert store.remove_slang("5001", "摸鱼王")
    assert not store.list_slang("5001")

    # 3) Six-tier affection + dual anti-collapse damping
    aff = AffectionEngine(os.path.join(tmp, "aff_unit.db"), passive_cooldown_s=60.0)
    r1 = aff.apply_interaction("5001", "u1", "小明", "谢谢小无请你喝奶茶！", mentioned=True, now=1000.0)
    assert r1["score"] == 1.5 and r1["stage"]["label"] == "正常"

    # Set to Close (50) -> hostile banter with 哈哈 should trigger banter shield
    aff.set_score("5001", "u1", 50.0)
    r_shield = aff.apply_interaction("5001", "u1", "小明", "哈哈开玩笑的你个蠢货🐶", now=1100.0)
    assert r_shield["delta"] == 0.0 and r_shield["reason"] == "banter_shield"

    # Real hostility at 50 -> damped (3.0 * 0.6 = 1.8)
    r_dmg1 = aff.apply_interaction("5001", "u1", "小明", "滚蛋废物", now=1200.0)
    assert r_dmg1["delta"] == -1.8 and r_dmg1["score"] == 48.2

    # Repeated same-day hostility -> spiral decay & capped at DAILY_LOSS_CAP (6.0)
    for i in range(10):
        aff.apply_interaction("5001", "u1", "小明", "滚蛋蠢货", now=1300.0 + i * 10)
    after_spam = aff.get("5001", "u1")
    assert after_spam["score"] >= 44.0, f"daily loss cap breached: {after_spam['score']}"

    # Locked user ignores changes
    aff.set_locked("5001", "u1", True)
    locked_score = aff.get("5001", "u1")["score"]
    r_locked = aff.apply_interaction("5001", "u1", "小明", "谢谢夸夸", mentioned=True, now=5000.0)
    assert r_locked["score"] == locked_score and r_locked["reason"] == "locked"
    aff.close()


def test_owner_commands_and_end_to_end_pipeline():
    # Prefix required: bare commands without '/' must NOT trigger
    assert bot.handle_owner_command("6001", "加黑话：摸鱼=上班聊QQ") is None
    assert bot.handle_owner_command("6001", "记忆状态") is None
    assert "以 / 开头" in bot.handle_admin_command("状态")
    assert "管理通道" in bot.handle_admin_command("/状态")
    assert "好" in bot.handle_admin_command("/群 60001 活跃度 30%")
    assert "好" in bot.handle_admin_command("/群 60001 /活跃度 默认")

    # Owner deterministic P1 commands with '/' prefix
    assert "摸鱼" in bot.handle_owner_command("6001", "/加黑话：摸鱼=上班聊QQ")
    assert "摸鱼" in bot.handle_owner_command("6001", "/黑话列表")
    assert "已删除" in bot.handle_owner_command("6001", "/删黑话：摸鱼")

    assert "已记住本群画风" in bot.handle_owner_command("6001", "/加风格：早安=回一句快去买早饭")
    assert "早安" in bot.handle_owner_command("6001", "/风格列表")

    assert "45.0" in bot.handle_owner_command("6001", "/好感 20005 45")
    assert "锁定" in bot.handle_owner_command("6001", "/锁定好感 20005")
    assert "好感榜" in bot.handle_owner_command("6001", "/好感榜")

    assert "世界书" in bot.handle_owner_command("6001", "/加世界书：小无|星辰塔|城北最高的天文塔")
    assert "记忆状态" in bot.handle_owner_command("6001", "/记忆状态")
    assert "本地表情包" in bot.handle_owner_command("6001", "/表情包列表")

    # Group @mention + '/' prefix enforcement in handle_event
    async def _test_group_guards():
        bot.self_id = 99999
        bot.histories.clear()
        bot.last_spoke.clear()
        ws = _FakeWS()
        llm_calls = []

        async def _fake_cc(model, platform, sys_p, user_c, **kw):
            llm_calls.append(user_c)
            return "正常群聊回复"

        orig_cc = bot.chat_complete
        try:
            bot.chat_complete = _fake_cc
            # 1) Owner sends /视频生成：开 WITHOUT @bot -> must NOT toggle!
            await bot.handle_event(ws, {
                "post_type": "message", "message_type": "group",
                "group_id": 6002, "user_id": 10001,
                "sender": {"nickname": "主人"},
                "message": [{"type": "text", "data": {"text": "/视频生成：开"}}],
            })
            assert not bot.video_gen_enabled("6002"), "owner cmd without @ must not trigger"
            assert len(llm_calls) == 1

            # 2) Owner @bot WITHOUT '/' -> must NOT toggle!
            llm_calls.clear()
            await bot.handle_event(ws, {
                "post_type": "message", "message_type": "group",
                "group_id": 6002, "user_id": 10001,
                "sender": {"nickname": "主人"},
                "message": [
                    {"type": "at", "data": {"qq": "99999"}},
                    {"type": "text", "data": {"text": "视频生成：开"}},
                ],
            })
            assert not bot.video_gen_enabled("6002"), "owner cmd without / must not trigger"
            assert len(llm_calls) == 1

            # 3) Owner @bot WITH '/' -> triggers cleanly!
            llm_calls.clear()
            ws.sent.clear()
            await bot.handle_event(ws, {
                "post_type": "message", "message_type": "group",
                "group_id": 6002, "user_id": 10001,
                "sender": {"nickname": "主人"},
                "message": [
                    {"type": "at", "data": {"qq": "99999"}},
                    {"type": "text", "data": {"text": "/视频生成：开"}},
                ],
            })
            assert bot.video_gen_enabled("6002"), "owner @ + / must trigger"
            assert len(llm_calls) == 0

            # 4) Non-owner @bot normal chat mentioning "人格" without '/' -> NOT refused!
            ws.sent.clear()
            await bot.handle_event(ws, {
                "post_type": "message", "message_type": "group",
                "group_id": 6002, "user_id": 20005,
                "sender": {"nickname": "群友"},
                "message": [
                    {"type": "at", "data": {"qq": "99999"}},
                    {"type": "text", "data": {"text": "你今天人格很有趣呀"}},
                ],
            })
            assert len(llm_calls) == 1
            assert "主人说了算" not in ws.sent[0]["params"]["message"][0]["data"]["text"]

            # 5) Non-owner @bot WITH '/' owner command -> refused
            llm_calls.clear()
            ws.sent.clear()
            await bot.handle_event(ws, {
                "post_type": "message", "message_type": "group",
                "group_id": 6002, "user_id": 20005,
                "sender": {"nickname": "群友"},
                "message": [
                    {"type": "at", "data": {"qq": "99999"}},
                    {"type": "text", "data": {"text": "/改名：大傻子"}},
                ],
            })
            assert len(llm_calls) == 0
            assert "主人说了算" in ws.sent[0]["params"]["message"][0]["data"]["text"]
        finally:
            bot.chat_complete = orig_cc

    asyncio.run(_test_group_guards())

    # End-to-end: Bilibili card + @bot -> digest injected + sticker sent + self_fact stored
    async def _run():
        bot.self_id = 99999
        bot.histories.clear()
        bot.last_spoke.clear()
        ws = _FakeWS()
        captured = {}

        async def _fake_fetch_digest(session, bvid, page=1, **kw):
            return {
                "bvid": bvid, "title": "测试B站短片", "owner": "UP主甲",
                "tname": "生活", "duration": "3:00", "view": "5.0万",
                "like": "2000", "danmaku": "100",
                "desc": "讲述一杯奶茶的诞生",
                "subtitle": "第一步煮珍珠 / 第二步加鲜奶",
                "hot_comments": ["热评甲(99赞): 看饿了"],
                "visual_url": "https://i0.hdslb.com/bfs/videoshot/test.jpg",
                "visual_kind": "sprite",
            }

        async def _fake_chat_complete(model, platform, sys_p, user_c, **kw):
            captured["sys"] = sys_p
            captured["user"] = user_c
            return "我最喜欢三分糖芋泥波波，这视频看饿了！[贴图:喝奶茶]"

        async def _fake_fetch_img(sess, url):
            captured["img_url"] = url
            return "data:image/jpeg;base64,AAAA"

        orig_digest = bili_vision.fetch_bili_digest
        orig_cc = bot.chat_complete
        orig_img = bot.fetch_image_data_uri
        try:
            bili_vision.fetch_bili_digest = _fake_fetch_digest
            bot.chat_complete = _fake_chat_complete
            bot.fetch_image_data_uri = _fake_fetch_img
            bili_card = json.dumps({
                "app": "com.tencent.miniapp_01",
                "meta": {
                    "detail_1": {
                        "title": "哔哩哔哩",
                        "desc": "测试B站短片",
                        "qqdocurl": "https://www.bilibili.com/video/BV1xx411c7mD",
                    }
                },
            }, ensure_ascii=False)
            await bot.handle_event(ws, {
                "post_type": "message",
                "message_type": "group",
                "group_id": 6001,
                "user_id": 20005,
                "sender": {"nickname": "测试群友"},
                "message": [
                    {"type": "at", "data": {"qq": "99999"}},
                    {"type": "text", "data": {"text": "帮我看看星辰塔旁边拍的这个视频 "}},
                    {"type": "json", "data": {"data": bili_card}},
                ],
            })
        finally:
            bili_vision.fetch_bili_digest = orig_digest
            bot.chat_complete = orig_cc
            bot.fetch_image_data_uri = orig_img

        # Assertions on injected prompts
        assert "测试B站短片" in captured["sys"] and "第一步煮珍珠" in captured["sys"]
        assert "城北最高的天文塔" in captured["sys"], "Lorebook entry should be injected"
        assert "好感度为 45" in captured["sys"], "Affection hint should be injected"
        assert captured.get("img_url") == "https://i0.hdslb.com/bfs/videoshot/test.jpg"

        # Assertions on outbound: 1 text + 1 sticker image
        assert len(ws.sent) == 2, f"expected text + sticker, got {ws.sent}"
        text_msg = ws.sent[0]["params"]["message"][0]["data"]["text"]
        assert "[贴图:" not in text_msg and "芋泥波波" in text_msg
        img_seg = ws.sent[1]["params"]["message"][0]
        assert img_seg["type"] == "image"

        # Self-fact captured from bot's reply
        facts = bot.get_memory_engine().list_self_facts("小无")
        assert any("芋泥波波" in f for f in facts), f"self fact missing: {facts}"

    asyncio.run(_run())


def main():
    test_bili_vision_units()
    test_memory_bm25_episodes_selffacts_lorebook()
    test_social_stickers_slang_affection()
    test_owner_commands_and_end_to_end_pipeline()
    print("ALL P0/P1 MODULE TESTS PASSED")


if __name__ == "__main__":
    main()
