#!/bin/sh
# Pull the waylay base image through a working mirror and stage the New QQbot source.
set -e

echo "=== pull image ==="
docker pull docker.1ms.run/micuks/waylay:0.4.3
docker tag docker.1ms.run/micuks/waylay:0.4.3 micuks/waylay:0.4.3
echo "=== image ready ==="
docker images | grep waylay

echo "=== fetch source ==="
mkdir -p /opt/waylay
curl -sL -o /tmp/newqqbot.tar.gz \
  https://gh-proxy.com/https://github.com/WuZihang-bit/New-QQbot-After-NapCat-Revived/archive/refs/heads/main.tar.gz
ls -l /tmp/newqqbot.tar.gz
rm -rf /tmp/nqsrc
mkdir -p /tmp/nqsrc
tar -xzf /tmp/newqqbot.tar.gz -C /tmp/nqsrc
SRC=$(find /tmp/nqsrc -maxdepth 1 -type d -name 'New-QQbot*' | head -1)
echo "SRC=$SRC"
cp -a "$SRC"/. /opt/waylay/
ls /opt/waylay
echo "=== done ==="
