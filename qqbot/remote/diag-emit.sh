#!/bin/sh
echo "===== waylay 最后一次发出 onebot 事件的时间 ====="
docker logs -t waylay 2>&1 | tr -d '\r' | grep -E "\[onebot-events\]|\[onebot\] emit" | tail -5
echo
echo "===== 近 24h 发出的事件条数 ====="
docker logs --since 24h waylay 2>&1 | grep -c "onebot-events" || true
echo
echo "===== 最近一次收到 QQ 消息（内核层）====="
docker logs -t waylay 2>&1 | tr -d '\r' | grep -E "onRecvMsg|onMsgInfoListUpdate|onMsgPush" | tail -3
echo
echo "===== /api/status 的 bridge_ws_clients 与日志里 listener 相关 ====="
curl -s --max-time 5 http://127.0.0.1:13000/api/status | tr ',' '\n' | grep -E 'logged_in|uin|nickname|clients'
