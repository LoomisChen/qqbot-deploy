#!/bin/sh
cat > /opt/qqbot-bot/data/_join_matrix.py <<'PY'
import asyncio, json
import aiohttp

GID = "100000003"
SEQ = "1797147915284588"
UIN = "100000009"

async def call(ws, action, params):
    await ws.send_str(json.dumps({"action": action, "params": params, "echo": action}))
    while True:
        msg = await ws.receive(timeout=25)
        if msg.type != aiohttp.WSMsgType.TEXT:
            continue
        d = json.loads(msg.data)
        if d.get("echo") == action:
            return d

async def groups(ws):
    r = await call(ws, "__call", {"service": "GroupService", "method": "getGroupList", "args": [True]})
    data = r.get("data") or []
    if isinstance(data, dict):
        data = data.get("groupList") or data.get("groups") or []
    return [str(g.get("groupCode") or g.get("group_id")) for g in data if isinstance(g, dict)]

async def tryone(ws, label, method, args):
    r = await call(ws, "__call", {"service": "GroupService", "method": method, "args": args})
    print(f"{label}: rc={r.get('retcode')} data={json.dumps(r.get('data'), ensure_ascii=False)[:160]} msg={str(r.get('msg') or '')[:120]}", flush=True)
    await asyncio.sleep(3)
    ids = await groups(ws)
    print(f"   groups={ids}", flush=True)
    return GID in ids

async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001") as ws:
            print("before:", await groups(ws))
            cases = [
                ("joinGroup{groupCode}", "joinGroup", [{"groupCode": GID}]),
                ("joinGroup{gc,msgSeq}", "joinGroup", [{"groupCode": GID, "msgSeq": SEQ}]),
                ("joinGroup{gc,seq,type2}", "joinGroup", [{"groupCode": GID, "seq": SEQ, "type": 2}]),
                ("joinGroup{gc,msgSeq,sender}", "joinGroup", [{"groupCode": GID, "msgSeq": SEQ, "senderUin": UIN}]),
                ("reqToJoinGroup{groupCode}", "reqToJoinGroup", [{"groupCode": GID}]),
            ]
            for label, method, args in cases:
                if await tryone(ws, label, method, args):
                    print("JOINED", flush=True)
                    return
            print("NOT_JOINED", flush=True)

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_join_matrix.py 2>&1 | tail -20
rm -f /opt/qqbot-bot/data/_join_matrix.py
