echo "=== brain log (last 40) ==="
docker logs --tail 40 qqbot-group 2>&1 | tr -d "\r"
echo
echo "=== stats ==="
echo -n "收到消息: "; docker logs qqbot-group 2>&1 | grep -c "<- group"
echo -n "发出回复: "; docker logs qqbot-group 2>&1 | grep -c "\-> group"