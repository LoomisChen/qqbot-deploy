echo "=== 最近收到的消息 ==="
docker logs qqbot-group 2>&1 | tr -d "\r" | grep "<- group" | tail -12
echo
echo "=== 发出的回复 ==="
docker logs qqbot-group 2>&1 | tr -d "\r" | grep "\-> group" | tail -8
echo
echo "=== 计数 ==="
printf "收到=%s 回复=%s\n" "$(docker logs qqbot-group 2>&1 | grep -c "<- group" || true)" "$(docker logs qqbot-group 2>&1 | grep -c "-> group" || true)"
echo
echo "=== 当前策略 ==="
grep -E "^(REPLY_PROB|MIN_INTERVAL|HISTORY_SIZE)=" /opt/qqbot-bot/.env.group