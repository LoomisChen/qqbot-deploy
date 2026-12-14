#!/bin/sh
echo '== NTQQ group methods in major.node =='
docker exec waylay sh -lc 'grep -aoE "operate[A-Za-z]{2,24}|join[A-Za-z]{2,28}|getGroupNotif[a-zA-Z]*" /opt/QQ/resources/app/major.node 2>/dev/null | sort -u | head -40'
echo
echo '== invite/join related strings =='
docker exec waylay sh -lc 'grep -aoE "[A-Za-z]*Invite[A-Za-z]*|[A-Za-z]*joinGroup[A-Za-z]*|joinGroup[A-Za-z]*" /opt/QQ/resources/app/major.node /opt/QQ/resources/app/wrapper.node 2>/dev/null | sort -u | head -40'
echo
echo '== bridge HTTP routes =='
docker exec waylay sh -lc 'grep -rn "app.get\|app.post\|router\|/api/" /app/qq-bridge/src/server.js /app/qq-bridge/src/web/*.js 2>/dev/null | head -20'
