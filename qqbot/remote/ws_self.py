import asyncio
import json

import aiohttp

GROUP = 100000001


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
            login = await call(ws, "get_login_info")
            d = login.get("data") or {}
            print(f"get_login_info: user_id={d.get('user_id')} nickname={d.get('nickname')!r}")

            member = await call(ws, "get_group_member_info",
                                {"group_id": GROUP, "user_id": d.get("user_id")})
            m = member.get("data") or {}
            print(f"群名片 card={m.get('card')!r} nickname={m.get('nickname')!r} "
                  f"role={m.get('role')}")

            stranger = await call(ws, "get_stranger_info", {"user_id": d.get("user_id")})
            st = stranger.get("data") or {}
            print(f"get_stranger_info: nickname={st.get('nickname')!r} remark={st.get('remark')!r}")


asyncio.run(main())
