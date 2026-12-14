#!/bin/sh
cat > /opt/qqbot-bot/data/_live_join.py <<'PY'
import asyncio, json, sys
sys.path.insert(0, '/app')
import aiohttp
import onebot_bot as bot

async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:3001") as ws:
            # 已在群里的目标：joinGroup 应返回“已在群/无需加入”，不会骚扰任何人
            text = await bot.kernel_join(ws, "100000002")
            print("kernel_join on a group we are already in ->", text.replace("\n", " / "))
            # rpc 本身：拿一次 login info，验证 echo 匹配
            r = await bot.rpc(ws, "get_login_info", {}, timeout=10)
            print("rpc get_login_info ->", json.dumps(r.get("data"), ensure_ascii=False) if r else None)

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_live_join.py 2>&1 | tail -8
rm -f /opt/qqbot-bot/data/_live_join.py
sleep 6
echo '== bot reconnected? =='
docker logs --tail 4 qqbot-group 2>&1 | tail -4
