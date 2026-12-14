echo "=== 当前登录态 ==="
curl -s --max-time 6 http://127.0.0.1:13000/api/status | tr ',' '\n' | grep -E 'logged_in|uin|nickname|qrcode_available'
echo
echo "=== 刷新二维码 ==="
curl -s --max-time 8 http://127.0.0.1:13000/api/refresh-qr; echo
sleep 3
curl -s --max-time 6 -o /tmp/qr2.png -w 'http=%{http_code} bytes=%{size_download}\n' http://127.0.0.1:13000/qrcode.png
echo QR_B64_BEGIN
base64 -w0 /tmp/qr2.png
echo
echo QR_B64_END