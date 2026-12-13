#!/bin/sh
echo LOG: "$(tail -1 /var/log/astrbot-build2.log)"
echo VITE_PROCS: "$(ps -ef | grep -c '[v]ite build')"
ps -o pid,etime,time,rss -C node 2>/dev/null | head -3
free -m | sed -n 2p
docker images | grep astrbot || echo NO_IMAGE
