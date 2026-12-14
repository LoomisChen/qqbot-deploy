#!/bin/sh
echo '== actions.js tail =='
docker exec waylay sh -lc 'tail -20 /app/qq-bridge/src/onebot/actions.js'
echo
echo '== adapter dispatch =='
docker exec waylay sh -lc 'grep -n -B3 -A18 "handlers\[" /app/qq-bridge/src/onebot/adapter.js | head -60'
