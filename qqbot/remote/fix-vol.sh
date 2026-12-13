#!/bin/sh
set -e
cd /opt/qqbot-bot
echo "=== volumes ==="
docker volume ls --format '{{.Name}}'

docker compose -f docker-compose.waylay.yml down 2>&1 | tail -2

VOL=$(docker volume ls --format '{{.Name}}' | grep -E '_waylay_qq$' | head -1)
echo "using volume: $VOL"
docker run --rm -u 0 -v "$VOL":/data micuks/waylay:0.4.3 sh -c 'chown -R 1000:1000 /data && ls -ld /data'

echo "=== restart ==="
docker compose -f docker-compose.waylay.yml up -d 2>&1 | tail -3
sleep 40
docker ps --format '{{.Names}} | {{.Status}}' | grep waylay || echo "(waylay not running)"

echo
echo "=== logs ==="
docker logs --tail 30 waylay 2>&1 | tr -d '\r'

echo
echo "=== status ==="
curl -s --max-time 5 http://127.0.0.1:13000/api/status || echo "(status not up)"
echo
curl -s --max-time 5 -o /tmp/waylay-qr.png -w 'qr http=%{http_code} bytes=%{size_download}\n' http://127.0.0.1:13000/qrcode.png || true
