#!/bin/sh
I=micuks/waylay:0.4.3
echo "=== bridge 源码里与密码/登录相关的方法名 ==="
docker run --rm --entrypoint /bin/sh $I -c '
  grep -rhoE "(loginWithPassword|passwordLogin|quickLogin[A-Za-z]*|loginWith[A-Za-z]*|getLoginList|getQRCodePicture|sendSms|verifySms)" /app/qq-bridge/src /app/qq-bridge/*.js 2>/dev/null | sort | uniq -c | sort -rn | head -20
'
echo
echo "=== 是否有 xdotool / VNC 等 GUI 自动化手段 ==="
docker run --rm --entrypoint /bin/sh $I -c 'for b in xdotool xwd import ffmpeg x11vnc websockify; do command -v $b >/dev/null && echo "  have $b"; done; echo "  (空 = 都没有)"'
echo
echo "=== NTQQ 内核里是否导出密码登录符号 ==="
docker run --rm --entrypoint /bin/sh $I -c 'ls /opt/QQ/resources/app/*.node 2>/dev/null; strings /opt/QQ/resources/app/wrapper.node 2>/dev/null | grep -iE "loginWithPassword|passwordLogin|LoginWithPassword" | head -5; echo "  ---"; strings /opt/QQ/resources/app/wrapper.node 2>/dev/null | grep -oE "quickLogin[A-Za-z]*" | sort -u | head -10'
