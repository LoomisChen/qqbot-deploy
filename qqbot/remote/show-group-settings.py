import json

import onebot_bot as B

G = "100000001"
p = B.persona_for(G)
ov = B.load_overrides().get("groups") or {}
pinned = B.load_personas().get("groups") or {}

print("== 群A (100000001) ==")
print("  人设      :", p["name"], f"({len(p['prompt'])} 字)")
print("  活跃度    :", f"{p['reply_prob']:.0%}", f"(约每 {B._every_n(p['reply_prob'])} 条/次)")
print("  冷却      :", f"{p['min_interval']:.0f}s")
print("  模型      :", p.get("model") or f"{B.MODEL}（全局默认）")
print("  思考强度  :", p.get("reasoning_effort") or "默认")
print("  联网      :", B.search_label(p))
print("  看图      :", "开" if B.vision_enabled() else "关")
print()
print("该群是否有覆盖：")
print("  personas.json groups :", "有" if G in pinned else "无")
print("  data 运行期覆盖       :", json.dumps(ov.get(G) or {}, ensure_ascii=False)[:80] or "无")
print()
print("== 三个群对照 ==")
for gid, name in (("100000001", "群A"),
                  ("100000002", "群B"),
                  ("100000003", "群C")):
    q = B.persona_for(gid)
    print(f"  {name:12} 人设={q['name']:6} 活跃={q['reply_prob']:.0%} "
          f"模型={q.get('model') or 'default':11} 思考={q.get('reasoning_effort') or '-':4} "
          f"覆盖={'有' if (gid in pinned or gid in ov) else '无'}")
