import asyncio
import json

import aiohttp


async def call(ws, action, params=None, echo="p"):
    await ws.send_str(json.dumps({"action": action, "params": params or {}, "echo": echo}))
    while True:
        msg = await asyncio.wait_for(ws.receive(), timeout=10)
        if msg.type != aiohttp.WSMsgType.TEXT:
            continue
        data = json.loads(msg.data)
        if data.get("echo") == echo:
            return data


async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001", timeout=15) as ws:
            r = await call(ws, "get_group_list")
            for g in r.get("data") or []:
                print(f"{g.get('group_id')}\t{g.get('group_name')}\t{g.get('member_count')}")


asyncio.run(main())
