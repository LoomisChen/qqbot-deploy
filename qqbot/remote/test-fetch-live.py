import asyncio

import aiohttp

import onebot_bot as B

URL = "http://127.0.0.1:3001/file/1dab52b60c28c4169894045ea99ee0f8.jpg"


async def main():
    async with aiohttp.ClientSession() as s:
        uri = await B.fetch_image_data_uri(s, URL)
    print("data-uri chars:", len(uri or ""))


asyncio.run(main())
