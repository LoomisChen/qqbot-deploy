"""Sample the default persona and measure 哼 / 本小姐 / 好呀好呀 / 奶茶 / 券 density."""
import asyncio

import onebot_bot as B

MSGS = [
    "今天好困啊", "帮我看看这段代码为啥报错", "周末去哪玩好", "你怎么这么慢",
    "老板又让我加班", "推荐个游戏", "在吗", "这方案靠谱吗",
    "中午吃啥", "周末想请大家吃饭", "这游戏打折多少钱", "帮我订个餐厅",
]
WORDS = ("哼", "本小姐", "好呀好呀", "这算什么", "奶茶", "团购", "券")


async def main():
    prompt = (B.load_personas().get("default") or {}).get("prompt") or B.SYSTEM_PROMPT
    print(f"prompt chars: {len(prompt)}\n")
    counts = {w: 0 for w in WORDS}
    for i, msg in enumerate(MSGS, 1):
        sp = prompt
        hint = B.avoid_hint("group:100000001")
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
        B.remember_reply("group:100000001", ans)
        for w in WORDS:
            if w in ans:
                counts[w] += 1
        mark = "哼" if "哼" in ans else "  "
        print(f"{i:2}. {mark} {ans[:60]}")
    n = len(MSGS)
    print()
    print("  ".join(f"{w}={counts[w]}/{n}" for w in WORDS))


asyncio.run(main())
