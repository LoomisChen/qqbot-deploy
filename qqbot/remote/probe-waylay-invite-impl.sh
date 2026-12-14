#!/bin/sh
echo '== set_group_add_request impl =='
docker exec waylay sh -lc 'grep -rn "set_group_add_request" /app/qq-bridge/src --include="*.js" | head; echo ---; grep -rn -A12 "set_group_add_request" /app/qq-bridge/src/onebot/actions.js 2>/dev/null | head -30'
echo
echo '== message segment conversion (json/xml/card) =='
docker exec waylay sh -lc 'grep -rn "json\|xml\|card" /app/qq-bridge/src/onebot/events.js | grep -i "type\|seg" | head -20'
echo
echo '== group notify conversion call sites =='
docker exec waylay sh -lc 'grep -rn "_onGroupNotifyChange\|onGroupNotifyChange" /app/qq-bridge/src | head'
