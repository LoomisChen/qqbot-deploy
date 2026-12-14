#!/bin/sh
echo "===== 时间 / 负载 ====="
date; uptime
echo
echo "===== 容器状态 ====="
docker ps -a --format '{{.Names}} | {{.Status}} | {{.Image}}'
echo
echo "===== 资源 ====="
free -m
df -h / | tail -1
echo
echo "===== waylay 登录态 ====="
curl -s --max-time 6 http://127.0.0.1:13000/api/status || echo "(状态接口无响应)"
echo
echo
echo "===== 群聊大脑日志（最后 40 行）====="
docker logs --tail 40 qqbot-group 2>&1 | tr -d '\r'
echo
echo "===== waylay 日志（最后 20 行）====="
docker logs --tail 20 waylay 2>&1 | tr -d '\r'
