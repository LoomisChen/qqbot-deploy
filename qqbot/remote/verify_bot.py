"""Verify the fixed production path: forced search must inflate prompt_tokens."""
import asyncio

import onebot_bot as B


async def main():
    print(f"config: model={B.MODEL} search={B.ENABLE_SEARCH} on_at={B.SEARCH_ON_AT}")
    q = "群聊记录：\n群友: 今天杭州天气怎么样\n\n请接着聊一句。"
    for use_search in (False, True):
        kwargs = B.search_kwargs(use_search)
        sys_prompt = B.SYSTEM_PROMPT + (B.SEARCH_HINT if use_search else "")
        r = await B.llm.chat.completions.create(
            model=B.MODEL,
            messages=[{"role": "system", "content": sys_prompt},
                      {"role": "user", "content": q}],
            temperature=0.9,
            timeout=120,
            **kwargs,
        )
        u = r.usage
        print(f"search={use_search} prompt_tokens={u.prompt_tokens} "
              f"-> {(r.choices[0].message.content or '')[:130]}")


asyncio.run(main())
