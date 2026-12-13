#!/bin/sh
# dump QR as base64 for local reconstruction
echo "QR_B64_BEGIN"
base64 -w0 /tmp/waylay-qr.png
echo
echo "QR_B64_END"
echo "--- status ---"
curl -s --max-time 5 http://127.0.0.1:13000/api/status
