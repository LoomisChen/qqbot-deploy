#!/bin/sh
for m in docker.m.daocloud.io/docker.io docker.1panel.live docker.1ms.run hub.rat.dev dockerproxy.net; do
  out=$(timeout 18 docker pull $m/micuks/waylay:0.4.3 2>&1 | head -1)
  echo MIRROR $m :: $out
done
echo ---DAOCLOUD_SHORT---
timeout 18 docker pull docker.m.daocloud.io/micuks/waylay:0.4.3 2>&1 | head -1
