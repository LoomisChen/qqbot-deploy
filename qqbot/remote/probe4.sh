#!/bin/sh
I=micuks/waylay:0.4.3
echo "=== src tree ==="
docker run --rm --entrypoint /bin/sh $I -c 'find /app/qq-bridge/src -maxdepth 2 -type f | sort'
echo
echo "=== index.js ==="
docker run --rm --entrypoint /bin/sh $I -c 'cat /app/qq-bridge/src/index.js'
