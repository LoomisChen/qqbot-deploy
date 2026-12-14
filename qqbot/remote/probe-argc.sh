#!/bin/sh
cat > /opt/qqbot-bot/data/_argc_probe.py <<'PY'
import asyncio, json
import aiohttp

METHODS = ["joinGroup", "fetchGroupNotify", "operateSysNotify", "operateSysNotifyV2",
           "reqToJoinGroup", "getGroupInfoForJoinGroup", "getInviteJoinGroupArkInfo",
           "getGroupArkInviteState", "queryJoinGroupCanNoVerify", "getJoinGroupLink"]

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
            for m in METHODS:
                r = await call(ws, "__call", {"service": "GroupService", "method": m, "args": []})
                msg = str(r.get("msg") or "")
                print(f"{m:26s} rc={r.get('retcode')} {msg[:110]}", flush=True)

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_argc_probe.py 2>&1 | tail -14
rm -f /opt/qqbot-bot/data/_argc_probe.py
