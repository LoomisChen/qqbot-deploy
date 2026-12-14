#!/bin/sh
echo '== server.js routes =='
docker exec waylay sh -lc 'grep -nE "urlPath ===|urlPath\.startsWith|case \"/" /app/qq-bridge/src/server.js | head -30'
echo
echo '== listener.js: subscribed event names =='
docker exec waylay sh -lc 'grep -nE "on[A-Z][A-Za-z]+" /app/qq-bridge/src/listener.js | head -40'
echo
echo '== events.js: eventName switch =='
docker exec waylay sh -lc 'grep -nE "eventName ===|onGroupNotify" /app/qq-bridge/src/onebot/events.js | head -30'
