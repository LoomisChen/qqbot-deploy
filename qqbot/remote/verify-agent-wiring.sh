#!/bin/sh
set -e
cd /opt/qqbot-bot
docker restart qqbot-group >/dev/null
sleep 6
echo '== bot logs =='
docker logs --tail 8 qqbot-group 2>&1 | tail -8
echo '== bot -> agent path (inside the bot container) =='
cat > /opt/qqbot-bot/data/_agent_probe.py <<'PY'
import asyncio, sys
sys.path.insert(0, '/app')
import onebot_bot as bot

async def main():
    print('health:', await bot._agent_call('GET', '/health'))
    started = await bot._agent_call('POST', '/run',
        {'task': '用 qqbotctl 看 qqbot-group 最近 3 行日志，一句话总结'}, timeout=12)
    print('submit:', started)
    rid = started['id']
    status = None
    for _ in range(40):
        await asyncio.sleep(3)
        status = await bot._agent_call('GET', f'/run/{rid}', timeout=8)
        print('  ', status['status'], 'steps=', status.get('steps'))
        if status['status'] in ('done', 'failed', 'stopped', 'timeout'):
            break
    print('---- reply ----')
    print(bot.format_agent_result(status)[:600])
    print('list:', bot.format_agent_list((await bot._agent_call('GET', '/runs?limit=5')).get('runs') or [])[:400])

asyncio.run(main())
PY
docker exec qqbot-group python /app/data/_agent_probe.py 2>&1 | tail -25
rm -f /opt/qqbot-bot/data/_agent_probe.py
