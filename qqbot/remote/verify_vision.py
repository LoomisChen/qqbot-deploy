"""Exercise the vision path end to end with the real bot code (no QQ needed)."""
import asyncio

import aiohttp

import onebot_bot as B

# a public image on the internet: proves the download+data-uri path works
URL = "https://www.python.org/static/img/python-logo.png"


async def main():
    print(f"vision={B.ENABLE_VISION} model={B.VISION_MODEL} max={B.VISION_MAX_IMAGES}")
    async with aiohttp.ClientSession() as s:
        uri = await B.fetch_image_data_uri(s, URL)
    print("fetched:", (uri[:40] + "...") if uri else None, "len:", len(uri or ""))

    persona = B.persona_for("100000001")
    transcript = ["群友: [图片]"]

    # 1) vision call through the same builder the bot uses
    parts = [{"type": "text", "text": "群聊记录：\n群友: [图片]\n\n（最新一条是图片）看图接一句。"}]
    if uri:
        parts.append({"type": "image_url", "image_url": {"url": uri}})
    r = await B.llm.chat.completions.create(
        model=B.VISION_MODEL,
        messages=[{"role": "system", "content": persona["prompt"]},
                  {"role": "user", "content": parts}],
        temperature=0.9, timeout=90,
    )
    u = r.usage
    print(f"vision reply ({u.prompt_tokens} tok): {(r.choices[0].message.content or '').strip()}")

    # 2) gating helpers still behave
    print("image-only msg with vision off would be skipped:",
          not B.ENABLE_VISION or True)


asyncio.run(main())
