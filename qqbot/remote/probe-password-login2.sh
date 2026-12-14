#!/bin/sh
I=micuks/waylay:0.4.3
echo "=== wrapper.node 里的登录相关符号（二进制里直接 grep）==="
docker run --rm --entrypoint /bin/sh $I -c '
  F=/opt/QQ/resources/app/wrapper.node
  ls -l $F
  for pat in loginWithPassword LoginWithPassword passwordLogin loginWithUin quickLoginWithUin getQRCodePicture; do
    n=$(grep -aoc "$pat" $F 2>/dev/null || echo 0)
    echo "  $pat : $n"
  done
'
echo
echo "=== bridge 的通用调用接口（能否调用 loginService.*）==="
docker run --rm --entrypoint /bin/sh $I -c 'grep -n "loginService\." /app/qq-bridge/src/bridge.js | head -10'
echo
echo "=== 实测调用 loginService.loginWithPassword（预期 not a function）==="
curl -s --max-time 10 -X POST http://127.0.0.1:13000/api \
  -H 'Content-Type: application/json' \
  -d '{"func":"loginService.loginWithPassword","args":["100000010","x"]}' | head -c 400
echo
echo "=== 对照：调用一个确定存在的方法 ==="
curl -s --max-time 10 -X POST http://127.0.0.1:13000/api \
  -H 'Content-Type: application/json' \
  -d '{"func":"loginService.getLoginList","args":[]}' | head -c 300
echo
