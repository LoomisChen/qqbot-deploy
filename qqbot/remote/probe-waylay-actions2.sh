#!/bin/sh
echo '== layout =='
docker exec waylay sh -lc 'ls -la /app/qq-bridge | head -20; echo ---; cat /proc/1/cmdline | tr "\0" " "; echo'
echo
echo '== action names =='
docker exec waylay sh -lc 'grep -rhoE "set_group_add_request|set_friend_add_request|get_group_list|send_group_msg|set_group_leave|get_group_member_list" /app/qq-bridge --include="*.js" --include="*.ts" 2>/dev/null | sort | uniq -c | sort -rn | head -15'
echo
echo '== request_type =='
docker exec waylay sh -lc 'grep -rn "request_type" /app/qq-bridge --include="*.js" --include="*.ts" 2>/dev/null | head -10'
echo
echo '== invite =='
docker exec waylay sh -lc 'grep -rln "invite" /app/qq-bridge --include="*.js" --include="*.ts" 2>/dev/null | head -10'
