#!/bin/sh
cat > /opt/qqbot-bot/data/_state_check.py <<'PY'
import asyncio, json
import aiohttp

async def call(ws, action, params):
    await ws.send_str(json.dumps({"action": action, "params": params, "echo": action}))
    while True:
        msg = await ws.receive(timeout=25)
        if msg.type != aiohttp.WSMsgType.TEXT:
            continue
        d = json.loads(msg.data)
        if d.get("echo") == action:
            return d

async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001") as ws:
            r = await call(ws, "get_group_list", {})
            data = r.get("data") or []
            print("onebot groups:", [(str(g.get("group_id")), g.get("group_name")) for g in data])
            r2 = await call(ws, "__call", {"service": "GroupService", "method": "getGroupList", "args": [True]})
            print("kernel getGroupList:", json.dumps(r2.get("data"), ensure_ascii=False)[:300])

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_state_check.py 2>&1 | tail -6
rm -f /opt/qqbot-bot/data/_state_check.py
echo '== recent waylay group events =='
docker logs --since 5m waylay 2>&1 | grep -iE 'onGroupAdd|onGroupListUpdate|join|invite' | tail -10
