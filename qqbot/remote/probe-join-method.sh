#!/bin/sh
cat > /opt/qqbot-bot/data/_dump.py <<'PY'
import asyncio, json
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
    with open("/app/data/_introspect.json", "w", encoding="utf-8") as fh:
        json.dump(data.get("data") or {}, fh, ensure_ascii=False)

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_dump.py
rm -f /opt/qqbot-bot/data/_dump.py
ls -l /opt/qqbot-bot/data/_introspect.json
echo '== joinGroup context =='
python3 - <<'PY'
import json, re
dom = json.load(open('/opt/qqbot-bot/data/_introspect.json', encoding='utf-8'))
print('top keys:', list(dom.keys()))

def walk(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from walk(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, node

for path, val in walk(dom):
    if isinstance(val, str) and val in ("joinGroup", "fetchGroupNotify", "operateGroupReqNotify"):
        print(f"{val}: {path}")
PY
