#!/bin/sh
# Re-apply the waylay patch after the container has been recreated.
# NOTE: restarting waylay invalidates the QQ login -> a QR scan is required.
set -e
SRC=/opt/waylay-patch/actions.js.patched
[ -f "$SRC" ] || { echo "missing $SRC"; exit 1; }
docker cp "$SRC" waylay:/app/qq-bridge/src/onebot/actions.js
docker restart waylay >/dev/null
echo "patched + restarted; scan the QR at http://127.0.0.1:13000/qrcode.png"
