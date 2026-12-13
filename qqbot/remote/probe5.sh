#!/bin/sh
I=micuks/waylay:0.4.3
echo "=== server.js (routes) ==="
docker run --rm --entrypoint /bin/sh $I -c 'grep -n "url\|pathname\|route\|res.end\|writeHead" /app/qq-bridge/src/server.js | head -60'
echo
echo "=== qrcode.html ==="
docker run --rm --entrypoint /bin/sh $I -c 'cat /app/qq-bridge/src/web/qrcode.html'
echo
echo "=== bridge.js: qr / login bits ==="
docker run --rm --entrypoint /bin/sh $I -c 'grep -n "qr\|Qr\|QR\|login\|Login\|quickLogin" /app/qq-bridge/src/bridge.js | head -80'
