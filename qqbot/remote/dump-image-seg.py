import asyncio
import json

import aiohttp


async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001", timeout=20) as ws:
            print("listening 90s for image segments ...", flush=True)
            try:
                async for msg in ws:
                    if msg.type != aiohttp.WSMsgType.TEXT:
                        continue
                    ev = json.loads(msg.data)
                    if ev.get("post_type") != "message":
                        continue
                    for seg in ev.get("message") or []:
                        if seg.get("type") != "image":
                            continue
                        d = seg.get("data") or {}
                        print(json.dumps({k: (str(v)[:120]) for k, v in d.items()},
                                         ensure_ascii=False), flush=True)
                        break
            except asyncio.TimeoutError:
                pass


asyncio.run(main())
