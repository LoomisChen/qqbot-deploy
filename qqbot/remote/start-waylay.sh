#!/bin/sh
set -e
echo "=== 1. brain image deps ==="
docker run --rm qqbot:local python -c "import aiohttp, openai; print('aiohttp', aiohttp.__version__, '| openai', openai.__version__)"

echo
echo "=== 2. volume ownership ==="
docker volume create waylay_qq >/dev/null
docker run --rm -u 0 -v waylay_qq:/data micuks/waylay:0.4.3 sh -c 'mkdir -p /data && chown -R 1000:1000 /data && ls -ld /data'

echo
echo "=== 3. start waylay ==="
cd /opt/qqbot-bot
docker compose -f docker-compose.waylay.yml up -d 2>&1 | tail -5
sleep 30
docker ps --format '{{.Names}} | {{.Status}}' | grep waylay || echo "(waylay not running)"

echo
echo "=== 4. logs ==="
docker logs --tail 45 waylay 2>&1 | tr -d '\r'

echo
echo "=== 5. api/status ==="
curl -s --max-time 5 http://127.0.0.1:13000/api/status || echo "(status endpoint not up yet)"
echo
echo "=== 6. qrcode png ==="
curl -s --max-time 5 -o /tmp/waylay-qr.png -w 'http=%{http_code} bytes=%{size_download}\n' http://127.0.0.1:13000/qrcode.png || true
