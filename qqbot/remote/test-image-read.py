import asyncio

import aiohttp

URL = "http://127.0.0.1:3001/file/1dab52b60c28c4169894045ea99ee0f8.jpg"
EXPECT = 184463


async def main():
    async with aiohttp.ClientSession() as s:
        async with s.get(URL, timeout=30) as resp:
            head = dict(resp.headers)
            cl = head.get("Content-Length")
            chunked = head.get("Transfer-Encoding")
            print(f"status={resp.status} content-length={cl} transfer-encoding={chunked}")

            # 1) 旧写法：content.read(n)
            part = await resp.content.read(6 * 1024 * 1024 + 1)
            print(f"OLD  content.read(6MB+1) -> {len(part)} B "
                  f"{'（截断！）' if len(part) != EXPECT else '（完整）'}")

        async with s.get(URL, timeout=30) as resp2:
            # 2) 新写法：resp.read()
            whole = await resp2.read()
            print(f"NEW  resp.read()         -> {len(whole)} B "
                  f"{'（完整）' if len(whole) == EXPECT else '（不完整）'}")


asyncio.run(main())
