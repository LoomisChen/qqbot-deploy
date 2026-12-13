#!/bin/sh
# 重建群聊大脑容器并回显日志（部署脚本调用）
cd /opt/qqbot-bot || exit 1
docker compose -f docker-compose.group.yml up -d --force-recreate 2>&1 | tail -3
sleep 6
docker ps --format '{{.Names}} | {{.Status}}' | grep -E 'waylay|qqbot-group' || true
echo "--- 大脑日志 ---"
docker logs --tail 25 qqbot-group 2>&1 | tr -d '\r'
