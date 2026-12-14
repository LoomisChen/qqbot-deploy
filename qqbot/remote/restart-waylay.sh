#!/bin/sh
echo "===== 重启 waylay ====="
docker restart waylay
sleep 45
echo
echo "===== 状态 ====="
curl -s --max-time 8 http://127.0.0.1:13000/api/status
echo
echo
echo "===== 登录相关日志 ====="
docker logs -t --tail 40 waylay 2>&1 | tr -d '\r' | grep -iE "login|qr|success|failed|bridge" | tail -15
echo
echo "===== 容器 ====="
docker ps --format '{{.Names}} | {{.Status}}' | grep -E 'waylay|qqbot-group'
