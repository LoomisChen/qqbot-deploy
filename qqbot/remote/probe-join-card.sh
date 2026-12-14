#!/bin/sh
# One-off experiment: can the invite-card's (msgseq, groupcode) be fed to
# set_group_add_request the way a group-notification invite would be?
cat > /opt/qqbot-bot/data/_join_probe.py <<'PY'
import asyncio, json, sys
import aiohttp

CARD = {"groupcode": "100000003", "msgseq": "1797147915284588", "type": 2}

async def call(ws, action, params):
    await ws.send_str(json.dumps({"action": action, "params": params, "echo": action}))
    while True:
        msg = await ws.receive(timeout=20)
        if msg.type != aiohttp.WSMsgType.TEXT:
            continue
        data = json.loads(msg.data)
        if data.get("echo") == action:
            return data

async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001") as ws:
            before = await call(ws, "get_group_list", {})
            ids = [str(g.get("group_id")) for g in (before.get("data") or [])]
            print("groups before:", ids, flush=True)
            flag = f"{CARD['msgseq']}|{CARD['groupcode']}|{CARD['type']}"
            r = await call(ws, "set_group_add_request",
                           {"flag": flag, "sub_type": "invite", "approve": True})
            print("approve result:", json.dumps(r, ensure_ascii=False)[:300], flush=True)
            await asyncio.sleep(4)
            after = await call(ws, "get_group_list", {})
            ids2 = [str(g.get("group_id")) for g in (after.get("data") or [])]
            print("groups after:", ids2, flush=True)
            print("JOINED" if CARD["groupcode"] in ids2 else "NOT_JOINED", flush=True)

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_join_probe.py 2>&1 | tail -12
rm -f /opt/qqbot-bot/data/_join_probe.py
echo '== waylay errors =='
docker logs --since 2m waylay 2>&1 | grep -iE 'error|join|operateGroup' | tail -8
