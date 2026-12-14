import json
import onebot_bot as B

print("环境变量 REPLY_PROB / MIN_INTERVAL :", B.REPLY_PROB, "/", B.MIN_INTERVAL)
data = B.load_personas()
dflt = data.get("default") or {}
print("personas.json default            : reply_prob=", dflt.get("reply_prob"),
      " min_interval=", dflt.get("min_interval"))
print("personas.json groups             :", list((data.get("groups") or {}).keys()))
ov = B.load_overrides()
print("运行时覆盖 groups                :", ov.get("groups") or {})
print()
base = B.persona_for("__none__")
print(f"未单独配置的群 -> {base['reply_prob']:.0%}  冷却 {base['min_interval']:.0f}s")
for gid in ("100000001", "100000002", "100000003", "__private__"):
    p = B.persona_for(gid)
    print(f"  {gid:12} -> {p['reply_prob']:.0%}  冷却 {p['min_interval']:.0f}s  "
          f"人设={p['name']}  模型={p.get('model') or 'default'}")
