#!/bin/sh
echo '== waylay login =='
docker logs --tail 25 waylay 2>&1 | grep -iE 'login|logged in|online|uid|qrcode' | tail -10
echo
echo '== containers =='
docker ps --format '{{.Names}} {{.Status}}' | head -4
echo
cat > /opt/qqbot-bot/data/_call_probe.py <<'PY'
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
            login = await call(ws, "get_login_info", {})
            print("login:", json.dumps(login.get("data"), ensure_ascii=False))
            r = await call(ws, "__call", {"service": "Group", "method": "getGroupList", "args": [True]})
            print("getGroupList:", json.dumps(r, ensure_ascii=False)[:400])
            n = await call(ws, "__call", {"service": "Group", "method": "fetchGroupNotify", "args": []})
            print("fetchGroupNotify:", json.dumps(n, ensure_ascii=False)[:600])

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_call_probe.py 2>&1 | tail -12
rm -f /opt/qqbot-bot/data/_call_probe.py
