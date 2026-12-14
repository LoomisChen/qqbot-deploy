import asyncio
import json

import aiohttp

GROUPS = [100000001, 100000002]


async def call(ws, action, params=None, echo="p"):
    await ws.send_str(json.dumps({"action": action, "params": params or {}, "echo": echo}))
    while True:
        msg = await asyncio.wait_for(ws.receive(), timeout=20)
        if msg.type != aiohttp.WSMsgType.TEXT:
            continue
        data = json.loads(msg.data)
        if data.get("echo") == echo:
            return data


async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001", timeout=20) as ws:
            for gid in GROUPS:
                try:
                    r = await call(ws, "get_group_member_list", {"group_id": gid})
                    n = len(r.get("data") or [])
                    print(f"group {gid}: member_list status={r.get('status')} count={n}")
                except asyncio.TimeoutError:
                    print(f"group {gid}: member_list TIMEOUT")
            for action in ("get_friend_list",):
                try:
                    r = await call(ws, action)
                    print(f"{action}: status={r.get('status')} count={len(r.get('data') or [])}")
                except asyncio.TimeoutError:
                    print(f"{action}: TIMEOUT")


asyncio.run(main())
