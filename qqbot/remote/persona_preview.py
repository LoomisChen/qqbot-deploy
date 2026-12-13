"""Preview the 千问大小姐 persona on realistic group messages."""
import asyncio

import onebot_bot as B

MSGS = [
    "阿强: 大小姐，帮我写个周报开头",
    "小美: 请你喝奶茶！",
    "群友: 你怎么这么菜啊",
    "阿强: 今天午饭吃啥",
    "小美: 你一个月挣多少",
]

PERSONA = B.persona_for("100000001")


async def main():
    print(f"name={PERSONA['name']} prob={PERSONA['reply_prob']} "
          f"interval={PERSONA['min_interval']} search={PERSONA['search']}")
    print("prompt:", PERSONA["prompt"][:80].replace("\n", " "), "...\n")
    for msg in MSGS:
        r = await B.llm.chat.completions.create(
            model=B.MODEL,
            messages=[{"role": "system", "content": PERSONA["prompt"]},
                      {"role": "user", "content": f"群聊记录：\n{msg}\n\n请接着聊一句。"}],
            temperature=0.95,
            timeout=60,
        )
        print(f"群里: {msg}\n  她: {(r.choices[0].message.content or '').strip()}\n")


asyncio.run(main())
