#!/bin/sh
# Cancel the stalled pull and retry from another mirror.
pkill -f setup-waylay.sh 2>/dev/null || true
pkill -f 'docker pull' 2>/dev/null || true
sleep 3

echo START_HUBRAT
docker pull hub.rat.dev/micuks/waylay:0.4.3
RC=$?
echo "HUBRAT_EXIT=$RC"
if [ $RC -ne 0 ]; then
  echo FALLBACK_DOCKERPROXY
  docker pull dockerproxy.net/micuks/waylay:0.4.3
  echo "DOCKERPROXY_EXIT=$?"
fi
