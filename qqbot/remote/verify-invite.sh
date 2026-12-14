#!/bin/sh
set -e
cd /opt/qqbot-bot
docker restart qqbot-group >/dev/null
sleep 6
echo '== bot startup =='
docker logs --tail 7 qqbot-group 2>&1 | tail -7
echo '== 邀请列表（只读探针） =='
cat > /opt/qqbot-bot/data/_invite_probe.py <<'PY'
import asyncio, json, sys
sys.path.insert(0, '/app')
import onebot_bot as bot

class W:
    def __init__(self): self.sent = []
    async def send_str(self, p): self.sent.append(json.loads(p))

async def main():
    w = W()
    bot.CURRENT_WS = w
    await bot.handle_admin_private(w, bot.owner_id(), '邀请列表', [])
    print('回复：', w.sent[-1]['params']['message'][0]['data']['text'] if w.sent else '(无)')
    print('AUTO_JOIN =', bot.AUTO_JOIN, '| 主人 =', bot.owner_id())

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_invite_probe.py
rm -f /opt/qqbot-bot/data/_invite_probe.py
