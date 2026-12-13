"""Verify the 群B group really uses qwen4-max + reasoning_effort=max."""
import asyncio
import time

import onebot_bot as B

GID = "100000002"


async def main():
    p = B.persona_for(GID)
    print(f"group     : {GID}")
    print(f"persona   : {p['name']}")
    print(f"model     : {p['model'] or B.MODEL + ' (global)'}")
    print(f"effort    : {p['reasoning_effort']}")
    print(f"prompt len: {len(p['prompt'])} chars")
    print(f"other grp : model={B.persona_for('100000001')['model']} "
          f"effort={B.persona_for('100000001')['reasoning_effort']}")
    print()

    convo = "阿瓷: 你说要是有人把一段记忆整个端走，那他还是原来那个人吗"
    t0 = time.time()
    r = await B.llm.chat.completions.create(
        model=p["model"] or B.MODEL,
        messages=[
            {"role": "system", "content": p["prompt"]},
            {"role": "user", "content": f"群聊记录：\n{convo}\n\n"
                                        f"现在轮到你以「{p['name']}」的身份在群里说一句。"},
        ],
        temperature=0.75,
        timeout=180,
        **B.effort_kwargs(p),
    )
    dt = time.time() - t0
    u = r.usage
    rt = (getattr(u, "completion_tokens_details", None) or {})
    rt = getattr(rt, "reasoning_tokens", None) or (rt.get("reasoning_tokens") if isinstance(rt, dict) else None)
    print(f"latency {dt:.1f}s  prompt={u.prompt_tokens} completion={u.completion_tokens} "
          f"reasoning={rt}")
    print("reply:", (r.choices[0].message.content or "").strip())


asyncio.run(main())
