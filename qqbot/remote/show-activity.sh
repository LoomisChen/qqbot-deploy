#!/bin/sh
echo "=== .env.group（全局兜底）==="
grep -E '^(REPLY_PROB|MIN_INTERVAL|MODEL)=' /opt/qqbot-bot/.env.group
echo
echo "=== personas.json 的 default 与 groups ==="
sed -n '1,20p' /opt/qqbot-bot/personas.json
echo
echo "=== 运行时覆盖文件 ==="
cat /opt/qqbot-bot/data/persona_overrides.json
echo
echo "=== 实际生效（导入机器人模块计算）==="
docker run --rm --env-file /opt/qqbot-bot/.env.group \
  -v /opt/qqbot-bot/onebot_bot.py:/app/onebot_bot.py:ro \
  -v /opt/qqbot-bot/personas.json:/app/personas.json:ro \
  -v /opt/qqbot-bot/data:/app/data:ro \
  -v /opt/qqbot-bot/show-activity.py:/app/sa.py:ro \
  -w /app qqbot:local python sa.py
