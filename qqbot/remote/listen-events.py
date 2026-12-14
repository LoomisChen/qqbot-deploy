import asyncio
import json
import time

import aiohttp


async def main():
    seen = {}
    t0 = time.time()
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001", timeout=20) as ws:
            print("listening 30s ...")
            try:
                while time.time() - t0 < 30:
                    msg = await asyncio.wait_for(ws.receive(), timeout=5)
                    if msg.type != aiohttp.WSMsgType.TEXT:
                        continue
                    data = json.loads(msg.data)
                    key = data.get("post_type", "?")
                    if data.get("meta_event_type"):
                        key += "/" + data["meta_event_type"]
                    if data.get("message_type"):
                        key += "/" + data["message_type"]
                    seen[key] = seen.get(key, 0) + 1
            except asyncio.TimeoutError:
                pass
    print("events in 30s:", seen or "(none)")


asyncio.run(main())
