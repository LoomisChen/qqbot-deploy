#!/bin/sh
echo '== notify-ish events with timestamps =='
docker logs --timestamps --since 2026-12-13T15:30:00 waylay 2>&1 | grep -iE 'GroupNotif|onGroupAdd' | tail -12
echo
cat > /opt/qqbot-bot/data/_join_probe2.py <<'PY'
import asyncio, json
import aiohttp

GROUPCODE = "100000003"
CANDIDATES = [
    ("1797147390939873", 2),
    ("1797147390939873", 13),
    ("1797147915284588", 13),
]

async def call(ws, action, params):
    await ws.send_str(json.dumps({"action": action, "params": params, "echo": action}))
    while True:
        msg = await ws.receive(timeout=20)
        if msg.type != aiohttp.WSMsgType.TEXT:
            continue
        data = json.loads(msg.data)
        if data.get("echo") == action:
            return data

async def groups(ws):
    r = await call(ws, "get_group_list", {})
    return [str(g.get("group_id")) for g in (r.get("data") or [])]

async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001") as ws:
            print("before:", await groups(ws), flush=True)
            for seq, typ in CANDIDATES:
                flag = f"{seq}|{GROUPCODE}|{typ}"
                r = await call(ws, "set_group_add_request",
                               {"flag": flag, "sub_type": "invite", "approve": True})
                print(f"try {flag} -> retcode={r.get('retcode')}", flush=True)
                await asyncio.sleep(3)
                ids = await groups(ws)
                print("   groups:", ids, flush=True)
                if GROUPCODE in ids:
                    print("JOINED", flush=True)
                    return
            print("NOT_JOINED", flush=True)

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_join_probe2.py 2>&1 | tail -14
rm -f /opt/qqbot-bot/data/_join_probe2.py
echo '== waylay after =='
docker logs --since 2m waylay 2>&1 | grep -iE 'operateGroup|invite|error' | tail -6
