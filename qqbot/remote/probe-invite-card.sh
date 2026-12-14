#!/bin/sh
echo '== which GroupListener events actually fire =='
docker logs --since 2026-12-13T13:00:00 waylay 2>&1 | grep -oE 'nodeIKernelGroupListener/[A-Za-z0-9]+' | sort | uniq -c | sort -rn | head -20
echo
echo '== any invite/notify action in bridge =='
docker exec waylay sh -lc 'grep -rn "operateGroupReqNotify\|getGroupNotifies\|joinGroup" /app/qq-bridge/src /app/qq-bridge/node_modules 2>/dev/null | grep -v ".map" | head -20'
echo
echo '== NTQQ group service method names (d.ts / js) =='
docker exec waylay sh -lc 'grep -rhoE "join[A-Za-z]*Group[A-Za-z]*|operateGroup[A-Za-z]*|getGroupNotif[a-zA-Z]*" /app/qq-bridge/node_modules 2>/dev/null | sort | uniq -c | sort -rn | head -20'
