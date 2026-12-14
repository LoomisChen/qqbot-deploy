#!/bin/sh
echo '== events.js 580-720 =='
docker exec waylay sh -lc 'sed -n "580,720p" /app/qq-bridge/src/onebot/events.js'
echo
echo '== join-related actions =='
docker exec waylay sh -lc 'grep -rn "joinGroup\|join_group\|JoinGroup\|applyJoin\|groupLink\|inviteLink" /app/qq-bridge/src 2>/dev/null | head -15'
