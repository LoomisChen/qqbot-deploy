#!/bin/sh
cd /opt/qqbot-bot
echo "=== .env.group (脱敏) ==="
ls -l .env.group
sed -E 's/^(API_KEY=)(.{6}).*/\1\2****/' .env.group | grep -E '^(API_KEY|BASE_URL|MODEL|REPLY_PROB)='

echo
echo "=== 容器内用 openai SDK 实测 ==="
docker run --rm --env-file /opt/qqbot-bot/.env.group \
  -v /opt/qqbot-bot/llm_check.py:/app/llm_check.py:ro \
  qqbot:local python /app/llm_check.py

echo
echo "=== 重建群聊大脑 ==="
docker compose -f docker-compose.group.yml up -d --force-recreate 2>&1 | tail -3
sleep 8
docker ps --format '{{.Names}} | {{.Status}}' | grep -E 'waylay|qqbot-group'

echo
echo "=== 大脑日志 ==="
docker logs --tail 15 qqbot-group 2>&1 | tr -d '\r'
