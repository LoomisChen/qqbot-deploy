"""Exercise the owner-command parser + persistence without touching production data."""
import json
import os

import onebot_bot as B

B.OWNER_QQ = {"123456"}
B.DATA_DIR = "/tmp/owner-test"
B.OVERRIDES_FILE = os.path.join(B.DATA_DIR, "persona_overrides.json")
B._overrides_mtime = -1.0
B._overrides_cache = {}
os.makedirs(B.DATA_DIR, exist_ok=True)
if os.path.exists(B.OVERRIDES_FILE):
    os.remove(B.OVERRIDES_FILE)

GID = "100000001"
print("初始人格:", B.persona_for(GID)["name"], "| prob=", B.persona_for(GID)["reply_prob"])
print()

casual = ["今天天气不错", "你人格分裂吧", "火锅走起"]
print("=== 非指令（应全部返回 None）===")
for text in casual:
    print(f"  {text!r} -> {B.handle_owner_command(GID, text)}")
print()

print("=== 指令 ===")
for text in [
    "人格：你是个四十岁的暴躁老哥，说话很冲，爱抬杠，不超过25字。",
    "改名：暴躁老王",
    "活跃点",
    "你的人格",
    "闭嘴",
    "恢复默认",
    "人格：太短",
]:
    out = B.handle_owner_command(GID, text)
    p = B.persona_for(GID)
    print(f"  {text[:24]!r}\n    -> {out}\n    now: name={p['name']} prob={p['reply_prob']} "
          f"interval={p['min_interval']}")
print()

print("=== 落盘内容 ===")
with open(B.OVERRIDES_FILE, encoding="utf-8") as fh:
    print(json.dumps(json.load(fh), ensure_ascii=False, indent=1))

print()
print("=== 重启后是否还能读到（模拟容器重启）===")
B._overrides_mtime = -1.0
B._overrides_cache = {}
print("  persona:", B.persona_for(GID)["name"], B.persona_for(GID)["reply_prob"])
