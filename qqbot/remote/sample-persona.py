"""Sample the default persona and measure 奶茶 vs 团购券 vs 口癖 density separately."""
import asyncio

import onebot_bot as B

MSGS = [
    "今天好困啊",
    "帮我看看这段代码为啥报错",
    "周末去哪玩好",
    "你怎么这么慢",
    "老板又让我加班",
    "推荐个游戏",
    "在吗",
    "这方案靠谱吗",
    "中午吃啥",
    "周末想请大家吃饭",
    "这游戏打折多少钱",
    "帮我订个餐厅",
]
MILK = ("奶茶",)
COUPON = ("团购", "券", "比价")
TICS = ("这算什么", "包在本小姐身上", "好呀好呀", "本小姐")


async def main():
    data = B.load_personas()
    prompt = (data.get("default") or {}).get("prompt") or B.SYSTEM_PROMPT
    print(f"prompt chars: {len(prompt)}")
    milk = coupon = 0
    tics = {t: 0 for t in TICS}
    for msg in MSGS:
        r = await B.llm.chat.completions.create(
            model=B.MODEL,
            messages=[{"role": "system", "content": prompt},
                      {"role": "user", "content": f"群聊记录：\n阿强: {msg}\n\n"
                                                  f"现在轮到你以「千问」的身份在群里说一句。"}],
            temperature=0.75,
            timeout=90,
        )
        text = (r.choices[0].message.content or "").strip()
        m_hit = any(k in text for k in MILK)
        c_hit = any(k in text for k in COUPON)
        milk += m_hit
        coupon += c_hit
        for t in TICS:
            if t in text:
                tics[t] += 1
        tag = ("奶茶" if m_hit else "") + ("券" if c_hit else "")
        print(f"{tag:6} {text[:64]}")
    n = len(MSGS)
    print()
    print(f"奶茶: {milk}/{n}   团购券: {coupon}/{n}")
    print("口癖: " + "  ".join(f"{k}={v}" for k, v in tics.items()))


asyncio.run(main())
