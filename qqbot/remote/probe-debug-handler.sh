#!/bin/sh
echo '== __debug / __introspect handlers =='
docker exec waylay sh -lc 'grep -n -A25 "handlers.__introspect" /app/qq-bridge/src/onebot/actions.js | head -40'
echo '...'
docker exec waylay sh -lc 'grep -n -A30 "handlers.__debug" /app/qq-bridge/src/onebot/actions.js | head -45'
