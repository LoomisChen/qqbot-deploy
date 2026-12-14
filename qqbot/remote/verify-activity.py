"""Test the new 活跃度 commands without touching production state."""
import os
import shutil

import onebot_bot as B

B.DATA_DIR = "/tmp/act_test"
B.OVERRIDES_FILE = "/tmp/act_test/persona_overrides.json"
B._overrides_mtime = -1.0
B._overrides_cache = {}
shutil.rmtree(B.DATA_DIR, ignore_errors=True)
os.makedirs(B.DATA_DIR, exist_ok=True)

G = "100000002"
print("默认活跃度:", B.persona_for(G)["reply_prob"])
print()

cases = [
    "活跃度 30%", "活跃度 30", "活跃度0.5", "活跃度", "活跃度：80%",
    "活跃度 150%", "活跃度 abc", "活跃度 默认",
]
for text in cases:
    out = B.handle_owner_command(G, text)
    prob = B.persona_for(G)["reply_prob"]
    print(f"{text!r:16} -> {out}\n{'':18}   生效 reply_prob={prob}")
print()
print("-- 闲聊不应误触发 --")
for t in ["今天活跃度挺高啊", "这人真活跃", "活跃点吧"]:
    print(f"  {t!r} -> {B.handle_owner_command(G, t)}")
