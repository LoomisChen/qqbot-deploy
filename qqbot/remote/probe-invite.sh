#!/bin/sh
echo '== bot logs (last 30) =='
docker logs --tail 30 qqbot-group 2>&1 | tail -30
echo
echo '== waylay layout =='
docker exec waylay sh -lc 'ls / ; echo ---; ls /app 2>/dev/null | head -20; echo ---; find / -maxdepth 3 -name "*.js" -path "*node_modules*" 2>/dev/null | head -5' 2>&1 | head -40
