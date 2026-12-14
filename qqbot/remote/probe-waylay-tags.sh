#!/bin/sh
echo '== waylay tags on docker hub =='
curl -s --max-time 15 'https://hub.docker.com/v2/repositories/micuks/waylay/tags?page_size=30&ordering=last_updated' | tr ',' '\n' | grep -E '"name"' | head -15
echo
echo '== all onebot action handlers =='
docker exec waylay sh -lc 'grep -oE "^handlers\.[a-z_0-9]+" /app/qq-bridge/src/onebot/actions.js | sed "s/handlers\.//" | tr "\n" " "'
echo
echo '== any generic passthrough? =='
docker exec waylay sh -lc 'grep -nE "handlers\.[a-z_]*call|handlers\.debug|handlers\.raw|invoke" /app/qq-bridge/src/onebot/actions.js | head -10'
