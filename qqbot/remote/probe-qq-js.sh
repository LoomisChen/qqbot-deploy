#!/bin/sh
echo '== QQ app dir =='
docker exec waylay sh -lc 'ls /opt/QQ/resources/app | head -20; ls /opt/QQ/resources/app/*.js 2>/dev/null | head'
echo
echo '== invite_join handler in JS =='
docker exec waylay sh -lc 'grep -rn "invite_join" /opt/QQ/resources/app --include="*.js" 2>/dev/null | head -5'
echo
echo '== joinGroup strings with context (binary) =='
docker exec waylay sh -lc 'grep -aoE ".{0,40}joinGroup[A-Za-z]{0,20}.{0,40}" /opt/QQ/resources/app/major.node 2>/dev/null | head -12'
echo
echo '== group service notify getters =='
docker exec waylay sh -lc 'grep -aoE "getGroupNotif[a-zA-Z]{0,20}|operateGroupReqNotify[a-zA-Z]{0,10}" /opt/QQ/resources/app/major.node 2>/dev/null | sort -u | head'
