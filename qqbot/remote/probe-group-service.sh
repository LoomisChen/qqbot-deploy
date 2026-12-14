#!/bin/sh
cat > /opt/qqbot-bot/data/_introspect.py <<'PY'
import asyncio, json
import aiohttp

async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001") as ws:
            await ws.send_str(json.dumps({"action": "__introspect", "params": {}, "echo": "i"}))
            while True:
                msg = await ws.receive(timeout=30)
                if msg.type != aiohttp.WSMsgType.TEXT:
                    continue
                data = json.loads(msg.data)
                if data.get("echo") == "i":
                    break
    blob = json.dumps(data, ensure_ascii=False)
    print("payload size:", len(blob))
    out = data.get("data") or {}
    print("session services:", list((out.get("session") or {}).keys())[:20])
    gs = (out.get("session") or {}).get("GroupService") or (out.get("session") or {}).get("groupService")
    if gs:
        names = gs if isinstance(gs, list) else (gs.get("prototype") or gs.get("methods") or [])
        flat = [n if isinstance(n, str) else n.get("name") for n in names]
        print("GroupService methods:", len(flat))
        print("  join-ish:", [n for n in flat if n and ("join" in n.lower() or "invite" in n.lower())])
        print("  notify-ish:", [n for n in flat if n and "notif" in n.lower()])
        print("  all:", flat)
    else:
        print("no GroupService key; top-level keys:", list(out.keys()))

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_introspect.py 2>&1 | tail -25
rm -f /opt/qqbot-bot/data/_introspect.py
