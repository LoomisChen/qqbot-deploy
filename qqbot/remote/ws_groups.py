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
            for action in ("get_login_info", "get_group_list"):
                try:
                    r = await call(ws, action)
                except asyncio.TimeoutError:
                    print(f"{action}: TIMEOUT")
                    continue
                status = r.get("status")
                if action == "get_login_info":
                    d = r.get("data") or {}
                    print(f"login: uin={d.get('user_id')} nick={d.get('nickname')} status={status}")
                else:
                    groups = r.get("data") or []
                    print(f"groups: {len(groups)} status={status}")
                    for g in groups[:20]:
                        print(f"  - {g.get('group_id')} {g.get('group_name')} "
                              f"members={g.get('member_count')}")


asyncio.run(main())
