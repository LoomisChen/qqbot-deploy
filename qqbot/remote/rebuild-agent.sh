#!/bin/sh
set -e
cd /opt/dsh-agent/build
docker build -t dsh-agent:serve . >/dev/null 2>&1
docker rm -f dsh-agent >/dev/null 2>&1 || true
docker run -d --name dsh-agent --restart unless-stopped --network host \
  --memory=900m --memory-swap=1800m \
  -v /opt/dsh-agent:/data \
  -v /opt/qqbot-bot:/bot \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -e PORT=7788 -e HOST=127.0.0.1 \
  dsh-agent:serve
sleep 3
echo '== qqbotctl direct =='
docker exec dsh-agent qqbotctl ps
echo '== qqbotctl logs (3) =='
docker exec dsh-agent qqbotctl logs qqbot-group 3
