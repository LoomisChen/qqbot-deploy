#!/bin/sh
echo '== bot logs (since 15:30) =='
docker logs --since 2026-12-13T15:30:00 qqbot-group 2>&1 | tail -40
echo
echo '== bot logs: request / raw / invite =='
docker logs --since 2026-12-13T15:00:00 qqbot-group 2>&1 | grep -iE 'request|raw|invite|请求|邀请' | tail -20
echo
echo '== waylay logs (last 40) =='
docker logs --tail 40 waylay 2>&1 | tail -40
echo
echo '== waylay logs: notify/invite/error =='
docker logs --since 2026-12-13T15:00:00 waylay 2>&1 | grep -iE 'notify|invite|request|error' | tail -25
