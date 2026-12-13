#!/bin/sh
echo "--- status before ---"
curl -s --max-time 5 http://127.0.0.1:13000/api/status; echo
echo "--- refresh ---"
curl -s --max-time 10 http://127.0.0.1:13000/api/refresh-qr; echo
sleep 4
echo "--- png ---"
curl -s --max-time 6 -o /tmp/waylay-qr.png -w 'http=%{http_code} bytes=%{size_download}\n' http://127.0.0.1:13000/qrcode.png
md5sum /tmp/waylay-qr.png
echo "QR_B64_BEGIN"
base64 -w0 /tmp/waylay-qr.png
echo
echo "QR_B64_END"
