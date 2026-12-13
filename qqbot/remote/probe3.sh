#!/bin/sh
I=micuks/waylay:0.4.3
echo "=== / (root) ==="
docker run --rm --entrypoint /bin/sh $I -c 'ls -la / ; echo ---; cat /startup.sh 2>/dev/null | head -60'
echo
echo "=== /app ==="
docker run --rm --entrypoint /bin/sh $I -c 'ls -la /app; echo ---; ls -la /app/qq-bridge 2>/dev/null | head -40'
echo
echo "=== package.json ==="
docker run --rm --entrypoint /bin/sh $I -c 'cat /app/qq-bridge/package.json 2>/dev/null | head -60; echo ---; cat /app/package.json 2>/dev/null | head -40'
echo
echo "=== entrypoint ==="
docker run --rm --entrypoint /bin/sh $I -c 'cat /usr/local/bin/docker-entrypoint.sh 2>/dev/null | head -40; echo ---; ls /app/*.md /app/qq-bridge/*.md 2>/dev/null'
