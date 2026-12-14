#!/bin/sh
echo "===== waylay 自 17:00 起的关键事件 ====="
docker logs --since 2026-12-13T17:00:00Z waylay 2>&1 | tr -d '\r' \
  | grep -iE "kick|offline|relogin|login|qr|disconnect|closed|reconnect|fatal|error" | tail -25 || echo "  (无匹配)"
echo
echo "===== onNtMsgSyncStart / onSelfStatusChanged 出现次数（近 24h）====="
docker logs --since 24h waylay 2>&1 | grep -c "onNtMsgSyncStart" || true
docker logs --since 24h waylay 2>&1 | grep -c "onSelfStatusChanged" || true
echo
echo "===== waylay 最后 8 行（含时间）====="
docker logs -t --tail 8 waylay 2>&1 | tr -d '\r'
echo
echo "===== 容器启动时间 ====="
docker inspect waylay qqbot-group --format '{{.Name}} started={{.State.StartedAt}} restarts={{.RestartCount}}'
