#!/bin/sh
KEY=$(grep '^API_KEY=' /opt/qqbot-bot/.env.group | cut -d= -f2-)
timeout 150 docker run --rm --network host \
  -v /opt/dsh-agent:/data -w /data/work \
  -e DSH_HOME=/data/home -e BAILIAN_API_KEY="$KEY" \
  dsh-agent:local dsh headless --json '列一下 /data/work 里有什么，一句话' \
  2>/dev/null | head -14
echo '--- rc='$?
