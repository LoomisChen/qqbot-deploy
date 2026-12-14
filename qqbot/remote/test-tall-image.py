import asyncio
import base64

import onebot_bot as B

PNG = "/app/tall-test.png"
JPG = "/app/tall-test.jpg"


def uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(open(path, "rb").read()).decode()


async def main():
    for path, mime in ((PNG, "image/png"), (JPG, "image/jpeg")):
        raw = open(path, "rb").read()
        print(f"{path}: {len(raw)} B, parsed size = {B._image_size(raw)}")

    print("\n=== 视觉测试：能不能读出顶部/中部/底部三段文字 ===")
    r = await B.llm.chat.completions.create(
        model=B.VISION_MODEL,
        messages=[{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": uri(JPG, "image/jpeg")}},
            {"type": "text", "text": "把图里出现的所有文字按从上到下顺序列出来，只列文字。"},
        ]}],
        max_tokens=300,
        timeout=120,
    )
    out = (r.choices[0].message.content or "").strip()
    print("模型回答:", out)
    for tag in ("TOP-111", "MIDDLE-555", "BOTTOM-999"):
        print(f"  {tag}: {'✅ 读到' if tag in out else '❌ 没读到'}")


asyncio.run(main())
