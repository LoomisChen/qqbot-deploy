import asyncio
import json

import aiohttp


async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001", timeout=15) as ws:
            print("WS_CONNECTED")
            await ws.send_str(json.dumps({"action": "get_login_info", "params": {}, "echo": "probe"}))
            try:
                msg = await asyncio.wait_for(ws.receive(), timeout=8)
                print("REPLY:", msg.data[:400])
            except asyncio.TimeoutError:
                print("NO REPLY (bridge may wait for login)")
            info = await ws.receive(timeout=3) if False else None
    print("DONE")


asyncio.run(main())
