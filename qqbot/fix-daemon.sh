#!/bin/sh
# Raise pull concurrency, then hand off to the retrying watchdog.
pkill -f switch-pull.sh 2>/dev/null || true
pkill -f 'docker pull' 2>/dev/null || true
sleep 3

cat > /etc/docker/daemon.json <<'JSON'
{
  "registry-mirrors": ["https://docker.m.daocloud.io", "https://docker.1panel.live"],
  "log-driver": "json-file",
  "log-opts": {"max-size": "10m", "max-file": "3"},
  "max-concurrent-downloads": 8
}
JSON

systemctl restart docker
sleep 4
systemctl is-active docker

chmod +x /tmp/keep-pulling.sh
setsid nohup sh /tmp/keep-pulling.sh > /var/log/waylay-keep.log 2>&1 < /dev/null &
sleep 3
echo WATCHDOG_STARTED
