#!/bin/sh
# Build AstrBot from the source tree already on the server, fully detached.
set -e
mkdir -p /opt/astrbot
if [ ! -d /tmp/AstrBot-master ]; then
  echo "source missing"; exit 1
fi
docker build -f /opt/astrbot/Dockerfile.astrbot -t astrbot:local /tmp/AstrBot-master
