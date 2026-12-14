#!/bin/sh
echo "===== 登录后（近 20 分钟）====="
echo -n "  收到群消息: "; docker logs --since 20m qqbot-group 2>&1 | grep -c '<- group' || true
echo -n "  发出群回复: "; docker logs --since 20m qqbot-group 2>&1 | grep -c '\-> group' || true
echo -n "  收到私聊:   "; docker logs --since 20m qqbot-group 2>&1 | grep -c '<- private' || true
echo -n "  发出私聊:   "; docker logs --since 20m qqbot-group 2>&1 | grep -c '\-> private' || true
echo
echo "===== 近 20 分钟的回复与错误 ====="
docker logs -t --since 20m qqbot-group 2>&1 | tr -d '\r' | grep -E '\-> |error|Error|Traceback|异常|失败' | tail -20
echo
echo "===== waylay 是否成功发送过消息（内核层）====="
docker logs --since 20m waylay 2>&1 | tr -d '\r' | grep -E "sendMsg result|send_group_msg|onebot-actions" | tail -6
echo
echo "===== 登录态二次确认 ====="
curl -s --max-time 6 http://127.0.0.1:13000/api/status | tr ',' '\n' | grep -E 'logged_in|uin|nickname'
