#!/bin/sh
echo '== how the bridge gets the session =='
docker exec waylay sh -lc 'grep -rn "getGroupService\|this.session\s*=\|session =" /app/qq-bridge/src --include="*.js" | head -12'
echo
echo '== where session comes from =='
docker exec waylay sh -lc 'sed -n "1,40p" /app/qq-bridge/src/index.js 2>/dev/null; ls /app/qq-bridge/src'
echo
echo '== QQ bundle mentions of invite_join / joinGroup =='
docker exec waylay sh -lc 'grep -rl "invite_join" /opt/QQ/resources 2>/dev/null | head -5'
echo
echo '== node_modules top =='
docker exec waylay sh -lc 'ls /app/qq-bridge/node_modules | head -20; ls /app/qq-bridge/node_modules/@* 2>/dev/null | head -20'
