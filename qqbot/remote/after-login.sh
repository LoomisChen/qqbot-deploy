#!/bin/sh
echo "=== 1. waylay status ==="
curl -s --max-time 6 http://127.0.0.1:13000/api/status; echo

echo
echo "=== 2. onebot get_login_info (real account) ==="
docker run --rm --network host -v /opt/qqbot-bot/ws_probe.py:/app/ws_probe.py:ro qqbot:local python /app/ws_probe.py 2>&1 | tail -4

echo
echo "=== 3. start group brain ==="
cd /opt/qqbot-bot
docker compose -f docker-compose.group.yml up -d 2>&1 | tail -3
sleep 8
docker ps --format '{{.Names}} | {{.Status}}' | grep -E 'waylay|qqbot-group'

echo
echo "=== 4. brain logs ==="
docker logs --tail 20 qqbot-group 2>&1 | tr -d '\r'

echo
echo "=== 5. waylay clients after brain connect ==="
curl -s --max-time 6 http://127.0.0.1:13000/api/status | tr ',' '\n' | grep -E 'logged_in|uin|nickname|clients'
