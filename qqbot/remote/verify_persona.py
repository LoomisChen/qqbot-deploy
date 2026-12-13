"""Validate the per-group persona merge logic without touching live behaviour."""
import json

import onebot_bot as B

TEST = {
    "default": {"name": "默认人格", "prompt": "DEFAULT-PROMPT",
                "reply_prob": 0.1, "min_interval": 10},
    "groups": {
        "111": {"name": "群里的小明", "prompt": "你是个暴躁老哥，说话冲。",
                "reply_prob": 0.5},
        "222": {"name": "群里的阿花", "search": False, "min_interval": 5},
    },
}

with open("/tmp/personas_test.json", "w", encoding="utf-8") as fh:
    json.dump(TEST, fh, ensure_ascii=False)

B.PERSONAS_FILE = "/tmp/personas_test.json"
B._personas_mtime = -1.0

for gid in ("111", "222", "333"):
    p = B.persona_for(gid)
    print(f"group {gid}: name={p['name']!r} prob={p['reply_prob']} "
          f"interval={p['min_interval']} search={p['search']} prompt={p['prompt'][:20]!r}")

print()
print("hot reload: rewrite file, expect reload on next call")
TEST["groups"]["111"]["name"] = "改名后的小明"
with open("/tmp/personas_test.json", "w", encoding="utf-8") as fh:
    json.dump(TEST, fh, ensure_ascii=False)
import os
import time
time.sleep(0.05)
os.utime("/tmp/personas_test.json", None)
print("  group 111 name ->", B.persona_for("111")["name"])

print()
print("missing file should fall back to env defaults:")
B.PERSONAS_FILE = "/tmp/does-not-exist.json"
B._personas_mtime = -1.0
p = B.persona_for("999")
print(f"  name={p['name']!r} prob={p['reply_prob']} interval={p['min_interval']}")
