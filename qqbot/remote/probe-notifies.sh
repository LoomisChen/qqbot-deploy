#!/bin/sh
cat > /opt/qqbot-bot/data/_notify_probe.py <<'PY'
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

async def c(ws, method, args):
    r = await call(ws, "__call", {"service": "GroupService", "method": method, "args": args})
    text = json.dumps(r.get("data"), ensure_ascii=False) if r.get("retcode") == 0 else (r.get("msg") or "")
    return r.get("retcode"), text

async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001") as ws:
            for arg in [{}, [], 0, "", {"seq": "0"}, {"count": 20}, {"seq": ""}]:
                rc, text = await c(ws, "fetchGroupNotify", [arg])
                print(f"fetchGroupNotify({json.dumps(arg)}) rc={rc} {text[:200]}", flush=True)

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_notify_probe.py 2>&1 | tail -10
rm -f /opt/qqbot-bot/data/_notify_probe.py
