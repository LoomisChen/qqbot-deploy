"""Simulate a run of replies through the real avoid_hint/remember_reply guard."""
import asyncio

import onebot_bot as B

G = "100000001"
MSGS = [
    "今天好困啊", "帮我看看这段代码为啥报错", "周末去哪玩好", "你怎么这么慢",
    "老板又让我加班", "推荐个游戏", "在吗", "这方案靠谱吗",
    "中午吃啥", "周末想请大家吃饭", "这游戏打折多少钱", "帮我订个餐厅",
]
MILK = ("奶茶",)
COUPON = ("团购", "券", "比价")


async def main():
    prompt = (B.load_personas().get("default") or {}).get("prompt") or B.SYSTEM_PROMPT
    print(f"prompt chars: {len(prompt)}\n")
    milk = coupon = 0
    for i, msg in enumerate(MSGS, 1):
        sp = prompt
        hint = B.avoid_hint(f"group:{G}")
        if hint:
            sp += "\n" + hint
        r = await B.llm.chat.completions.create(
            model=B.MODEL,
            messages=[{"role": "system", "content": sp},
                      {"role": "user", "content": f"群聊记录：\n阿强: {msg}\n\n"
                                                  f"现在轮到你以「千问」的身份在群里说一句。"}],
            temperature=0.75,
            timeout=90,
        )
        ans = (r.choices[0].message.content or "").strip()
        B.remember_reply(f"group:{G}", ans)
        m = any(k in ans for k in MILK)
        c = any(k in ans for k in COUPON)
        milk += m
        coupon += c
        tag = ("奶茶" if m else "") + ("券" if c else "")
        guard = "GUARD" if hint else "     "
        print(f"{i:2}. {guard} {tag:6} {ans[:58]}")
    n = len(MSGS)
    print()
    print(f"奶茶 {milk}/{n}   团购券 {coupon}/{n}")


asyncio.run(main())
