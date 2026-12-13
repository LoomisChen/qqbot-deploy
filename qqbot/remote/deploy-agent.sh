#!/bin/sh
# Build and (re)start the cloud agent container.
set -e
cd /opt/dsh-agent/build
docker build -t dsh-agent:serve . 2>&1 | tail -6
docker rm -f dsh-agent >/dev/null 2>&1 || true
docker run -d --name dsh-agent --restart unless-stopped --network host \
  --memory=900m --memory-swap=1800m \
  -v /opt/dsh-agent:/data \
  -v /opt/qqbot-bot:/bot \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -e PORT=7788 -e HOST=127.0.0.1 \
  dsh-agent:serve
sleep 4
docker ps --format '{{.Names}} {{.Status}}' | head -5
echo '== health =='
docker run --rm --network host node:24-slim node -e \
  "fetch('http://127.0.0.1:7788/health').then(r=>r.text()).then(t=>console.log(t)).catch(e=>console.log('FAIL',e.message))"
echo '== logs =='
docker logs --tail 5 dsh-agent 2>&1
