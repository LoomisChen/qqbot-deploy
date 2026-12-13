#!/bin/sh
# Build a reusable dsh-agent image: node:24 + @deepseek-ai/dsh (headless CLI).
# npm needs a big V8 heap for this dependency tree; the box has 2 GB swap spare.
set -e
docker rm -f dsh-agent-build >/dev/null 2>&1 || true
docker run -d --name dsh-agent-build --memory=1500m --memory-swap=3200m \
  -e NPM_CONFIG_REGISTRY=https://registry.npmmirror.com \
  -e NODE_OPTIONS=--max-old-space-size=1400 \
  node:24-slim sh -lc '
    node -v
    npm i -g @deepseek-ai/dsh@0.2.2-rc.5 --no-fund --no-audit > /tmp/npm.log 2>&1
    echo "NPM_EXIT=$?"
    which dsh || true
    dsh --version 2>&1 | head -3
    tail -3 /tmp/npm.log
  '
sleep 5
docker ps --format '{{.Names}} {{.Status}}'
