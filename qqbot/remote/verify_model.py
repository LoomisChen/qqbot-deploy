"""Verify per-group model selection without touching production state."""
import os
import shutil

import onebot_bot as B

B.DATA_DIR = "/tmp/model_test"
B.OVERRIDES_FILE = "/tmp/model_test/persona_overrides.json"
B._overrides_mtime = -1.0
B._overrides_cache = {}
shutil.rmtree(B.DATA_DIR, ignore_errors=True)
os.makedirs(B.DATA_DIR, exist_ok=True)

G = "100000001"
print("global MODEL      :", B.MODEL)
print("persona model     :", B.persona_for(G)["model"], "(None = 用全局)")

print("\n-- 设置 qwen4-max --")
print(B.handle_owner_command(G, "模型：qwen4-max"))
print("persona model     :", B.persona_for(G)["model"])
print("另一个会话应仍默认:", B.persona_for("999999")["model"])

print("\n-- 查看 --")
print(B.handle_owner_command(G, "你的人格"))

print("\n-- 重置 --")
print(B.handle_owner_command(G, "模型：默认"))
print("persona model     :", B.persona_for(G)["model"])

print("\n-- 非指令不误触发 --")
for t in ["这模型挺贵的", "模型是什么", "换个模型吧"]:
    print(f"  {t!r} -> {B.handle_owner_command(G, t)}")
