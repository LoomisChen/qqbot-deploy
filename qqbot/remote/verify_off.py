"""Confirm search is fully disabled in the production path."""
import asyncio
import time

import onebot_bot as B


async def main():
    print(f"ENABLE_SEARCH={B.ENABLE_SEARCH} MODEL={B.MODEL}")
    for text, at in [("今天杭州天气怎么样", False), ("@小无 查一下新闻", True), ("哈哈哈", False)]:
        print(f"  wants_web({text!r}, at={at}) -> {B.wants_web(text, at)}")

    t0 = time.time()
    r = await B.llm.chat.completions.create(
        model=B.MODEL,
        messages=[{"role": "system", "content": B.SYSTEM_PROMPT},
                  {"role": "user", "content": "群聊记录：\n阿强: 今天午饭吃啥\n\n请接着聊一句。"}],
        temperature=0.9,
        timeout=60,
    )
    dt = time.time() - t0
    print(f"reply {dt:.1f}s prompt_tokens={r.usage.prompt_tokens} -> "
          f"{(r.choices[0].message.content or '')[:100]}")


asyncio.run(main())
