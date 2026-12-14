curl -s --max-time 8 -o /tmp/qr.png -w 'http=%{http_code} bytes=%{size_download}\n' http://127.0.0.1:13000/qrcode.png
md5sum /tmp/qr.png
echo QR_B64_BEGIN
base64 -w0 /tmp/qr.png
echo
echo QR_B64_END