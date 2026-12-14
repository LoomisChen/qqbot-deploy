#!/bin/sh
echo "===== 1. 登录态 ====="
curl -s --max-time 8 http://127.0.0.1:13000/api/status | tr ',' '\n' | grep -E 'logged_in|uin|nickname|forward_clients|qrcode_available'
echo
echo "===== 2. 大脑是否重连（最近日志）====="
docker logs -t --tail 12 qqbot-group 2>&1 | tr -d '\r'
echo
echo "===== 3. waylay 最近的登录事件 ====="
docker logs -t --tail 60 waylay 2>&1 | tr -d '\r' | grep -iE "login success|logged|Login success|quick login|QR" | tail -5
echo
echo "===== 4. 等 45 秒看是否有真实群消息进来 ====="
before=$(docker logs qqbot-group 2>&1 | grep -c '<- group' || true)
sleep 45
after=$(docker logs qqbot-group 2>&1 | grep -c '<- group' || true)
echo "  收到消息计数: $before -> $after (新增 $((after - before)))"
echo
echo "===== 5. 最近 5 条收发 ====="
docker logs -t --tail 20 qqbot-group 2>&1 | tr -d '\r' | grep -E '<- group|\-> group' | tail -5
