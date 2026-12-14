#!/bin/sh
cat > /opt/qqbot-bot/data/_live_join2.py <<'PY'
import asyncio, json, sys
sys.path.insert(0, '/app')
import aiohttp
import onebot_bot as bot

async def reader(ws):
    async for msg in ws:
        if msg.type != aiohttp.WSMsgType.TEXT:
            continue
        d = json.loads(msg.data)
        if d.get("post_type"):
            continue
        fut = bot._pending_rpc.get(str(d.get("echo") or ""))
        if fut is not None and not fut.done():
            fut.set_result(d)

async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001") as ws:
            task = asyncio.create_task(reader(ws))
            r = await bot.rpc(ws, "get_login_info", {}, timeout=10)
            print("rpc get_login_info ->", json.dumps((r or {}).get("data"), ensure_ascii=False))
            text = await bot.kernel_join(ws, "100000002")
            print("kernel_join(already in) ->", text.replace("\n", " / "))
            task.cancel()

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_live_join2.py 2>&1 | tail -8
rm -f /opt/qqbot-bot/data/_live_join2.py
sleep 6
echo '== bot back? =='
docker logs --tail 3 qqbot-group 2>&1 | tail -3
