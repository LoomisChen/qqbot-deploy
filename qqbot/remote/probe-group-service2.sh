#!/bin/sh
cat > /opt/qqbot-bot/data/_introspect2.py <<'PY'
import asyncio, json, re
import aiohttp

async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001") as ws:
            await ws.send_str(json.dumps({"action": "__introspect", "params": {}, "echo": "i"}))
            while True:
                msg = await ws.receive(timeout=30)
                if msg.type == aiohttp.WSMsgType.TEXT:
                    data = json.loads(msg.data)
                    if data.get("echo") == "i":
                        break
    blob = json.dumps(data, ensure_ascii=False)
    dom = data.get("data") or {}
    sess = dom.get("session") or {}
    print("session keys:", list(sess.keys())[:12])
    print("sample:", json.dumps(sess, ensure_ascii=False)[:1200])
    print()
    for kw in ("joinGroup", "operateGroupReqNotify", "getGroupNotifies", "dealGroupNotif", "joinGroupWith"):
        hits = re.findall(r'"[^"]*%s[^"]*"' % kw, blob)
        print(f"{kw}: {sorted(set(hits))[:8]}")
    for kw in ("notify", "Notify"):
        hits = sorted(set(re.findall(r'"([A-Za-z]*%s[A-Za-z]*)"' % kw, blob)))
        print(f"*{kw}*:", hits[:25])

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_introspect2.py 2>&1 | tail -20
rm -f /opt/qqbot-bot/data/_introspect2.py
