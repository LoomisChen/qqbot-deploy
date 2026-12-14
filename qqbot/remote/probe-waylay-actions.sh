#!/bin/sh
echo '== waylay tree =='
docker exec waylay sh -lc 'ls -la /qq-bridge | head -20'
echo
echo '== action names =='
docker exec waylay sh -lc 'grep -rhoE "\"(set_group_add_request|set_friend_add_request|get_group_list|get_login_info|send_group_msg|set_group_leave|join_group[a-z_]*)\"" /qq-bridge --include="*.js" 2>/dev/null | sort | uniq -c | sort -rn | head -20'
echo
echo '== request events =='
docker exec waylay sh -lc 'grep -rn "request_type" /qq-bridge --include="*.js" 2>/dev/null | head -8'
echo
echo '== invite handling =='
docker exec waylay sh -lc 'grep -rln "invite" /qq-bridge --include="*.js" 2>/dev/null | head -8'
