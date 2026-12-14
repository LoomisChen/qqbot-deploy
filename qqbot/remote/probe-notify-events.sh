#!/bin/sh
BEFORE=$(docker logs --tail 1 waylay 2>&1 | head -c 60)
cat > /opt/qqbot-bot/data/_notify_fetch.py <<'PY'
import asyncio, json
import aiohttp
async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001") as ws:
            await ws.send_str(json.dumps({"action": "__call", "params": {"service": "GroupService", "method": "fetchGroupNotify", "args": [{}]}, "echo": "f"}))
            for _ in range(3):
                msg = await ws.receive(timeout=10)
                if msg.type == aiohttp.WSMsgType.TEXT:
                    d = json.loads(msg.data)
                    if d.get("echo") == "f":
                        print("fetch ->", json.dumps(d.get("data"), ensure_ascii=False))
                        break
asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_notify_fetch.py 2>&1 | tail -3
rm -f /opt/qqbot-bot/data/_notify_fetch.py
sleep 2
echo '== waylay events after fetch =='
docker logs --timestamps --since 1m waylay 2>&1 | grep -iE 'notif|request|invite|Sys' | tail -12
