#!/bin/sh
echo "=== 公网出口 IP（多个源交叉验证）==="
echo -n "api.ipify.org     : "; curl -s --max-time 8 https://api.ipify.org; echo
echo -n "ifconfig.me       : "; curl -s --max-time 8 https://ifconfig.me; echo
echo -n "ipinfo.io/ip      : "; curl -s --max-time 8 https://ipinfo.io/ip; echo
echo
echo "=== 网卡上的地址 ==="
ip -4 addr show | grep -E 'inet ' | grep -v '127.0.0.1'
echo
echo "=== 到百炼的连通性 ==="
curl -s --max-time 10 -o /dev/null -w 'dashscope compatible-mode /models -> http=%{http_code} ip=%{remote_ip}\n' \
  https://dashscope.aliyuncs.com/compatible-mode/v1/models -H 'Authorization: Bearer test'
echo
echo "=== 出口 IP 是否固定（再测一次）==="
sleep 2
echo -n "again             : "; curl -s --max-time 8 https://api.ipify.org; echo
