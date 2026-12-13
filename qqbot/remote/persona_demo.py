"""Demo: same group message, different personas -> different voices."""
import asyncio

import onebot_bot as B

PERSONAS = {
    "暴躁老哥": "你是一个四十岁的暴躁老哥，在群里说话很冲、爱抬杠，但句句短，不超过30字。",
    "软萌妹妹": "你是群里一个软萌的女生，说话甜甜的，爱用语气词，不超过30字。",
    "秃头程序员": "你是群里一个熬夜写代码的程序员，说话爱带技术梗，自嘲脱发，不超过30字。",
    "默认小无": B.SYSTEM_PROMPT,
}

MSG = "群聊记录：\n阿强: 今天午饭吃啥\n小美: 我想吃火锅\n\n请接着聊一句。"


async def main():
    for name, prompt in PERSONAS.items():
        r = await B.llm.chat.completions.create(
            model=B.MODEL,
            messages=[{"role": "system", "content": prompt},
                      {"role": "user", "content": MSG}],
            temperature=0.9,
            timeout=60,
        )
        print(f"[{name}] {(r.choices[0].message.content or '').strip()}")


asyncio.run(main())
