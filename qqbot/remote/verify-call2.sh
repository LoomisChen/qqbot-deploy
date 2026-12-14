#!/bin/sh
cat > /opt/qqbot-bot/data/_call_probe2.py <<'PY'
import asyncio, json
import aiohttp

async def call(ws, action, params):
    await ws.send_str(json.dumps({"action": action, "params": params, "echo": action}))
    while True:
        msg = await ws.receive(timeout=25)
        if msg.type != aiohttp.WSMsgType.TEXT:
            continue
        data = json.loads(msg.data)
        if data.get("echo") == action:
            return data

async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001") as ws:
            r = await call(ws, "__call", {"service": "GroupService", "method": "getGroupList", "args": [True]})
            print("getGroupList retcode:", r.get("retcode"))
            gl = r.get("data")
            if isinstance(gl, list):
                print("  groups:", [(str(g.get("groupCode") or g.get("group_id")), g.get("groupName")) for g in gl][:6])
            n = await call(ws, "__call", {"service": "GroupService", "method": "fetchGroupNotify", "args": []})
            print("fetchGroupNotify:", json.dumps(n, ensure_ascii=False)[:900])

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_call_probe2.py 2>&1 | tail -10
rm -f /opt/qqbot-bot/data/_call_probe2.py
