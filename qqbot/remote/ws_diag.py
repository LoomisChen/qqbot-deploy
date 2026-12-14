import asyncio
import json

import aiohttp

GROUP = 100000001


async def call(ws, action, params=None, echo="p"):
    await ws.send_str(json.dumps({"action": action, "params": params or {}, "echo": echo}))
    while True:
        msg = await asyncio.wait_for(ws.receive(), timeout=15)
        if msg.type != aiohttp.WSMsgType.TEXT:
            continue
        data = json.loads(msg.data)
        if data.get("echo") == echo:
            return data


def fmt(ts):
    import datetime
    try:
        return datetime.datetime.fromtimestamp(int(ts)).strftime("%m-%d %H:%M:%S")
    except Exception:
        return str(ts)


async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001", timeout=20) as ws:
            info = await call(ws, "get_login_info")
            print("login:", info.get("status"), (info.get("data") or {}).get("nickname"))

            for action in ("get_group_list", "get_version_info"):
                r = await call(ws, action)
                d = r.get("data")
                if action == "get_group_list":
                    print(f"groups: {len(d or [])}", [g.get("group_name") for g in (d or [])])
                else:
                    print("version:", d)

            hist = await call(ws, "get_group_msg_history", {"group_id": GROUP, "count": 5})
            msgs = (hist.get("data") or {}).get("messages") or []
            print(f"\n最新 5 条群消息（history 接口）:")
            for m in msgs[-5:]:
                sender = (m.get("sender") or {}).get("nickname") or m.get("user_id")
                ts = m.get("time")
                print(f"  {fmt(ts)}  {sender}: {str(m.get('raw_message'))[:40]}")


asyncio.run(main())
