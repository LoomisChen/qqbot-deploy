#!/bin/sh
# Full path: owner DM -> console parser -> agent submit -> watcher -> outbox -> reply.
cat > /opt/qqbot-bot/data/_dm_probe.py <<'PY'
import asyncio, json, sys
sys.path.insert(0, '/app')
import onebot_bot as bot


class W:
    def __init__(self):
        self.sent = []

    async def send_str(self, payload):
        self.sent.append(json.loads(payload))


def texts(ws):
    return [m['params']['message'][0]['data']['text'] for m in ws.sent
            if m.get('action') == 'send_private_msg']


async def main():
    w = W()
    bot.CURRENT_WS = w
    owner = sorted(bot.OWNER_QQ)[0]

    await bot.handle_admin_private(w, owner, '跑 用 qqbotctl 看 qqbot-group 最近 3 行日志，一句话总结', [])
    print('submit reply:', texts(w)[-1][:120])

    for _ in range(60):
        await asyncio.sleep(3)
        if any('跑完了' in t or '跑挂了' in t for t in texts(w)):
            break

    for t in texts(w)[-3:]:
        print('---')
        print(t[:400])

    await bot.handle_admin_private(w, owner, '任务', [])
    print('--- 任务 ---')
    print(texts(w)[-1][:300])

    print('outbox left:', json.dumps(__import__('os').listdir(bot.AGENT_OUTBOX)))


asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_dm_probe.py 2>&1 | tail -30
rm -f /opt/qqbot-bot/data/_dm_probe.py
