#!/bin/sh
KEY=$(grep '^API_KEY=' /opt/qqbot-bot/.env.group | cut -d= -f2-)
echo '== run with danger-full-access + approval never =='
timeout 180 docker run --rm --network host \
  -v /opt/dsh-agent:/data -w /data/work \
  -e DSH_HOME=/data/home -e BAILIAN_API_KEY="$KEY" \
  dsh-agent:local dsh headless --json \
  --permission-mode danger-full-access --approval-policy never \
  '用 bash 执行 echo CLOUD_AGENT_OK，然后只回复命令输出' \
  2>/tmp/err.txt | tail -12
echo '--- stderr tail ---'
tail -3 /tmp/err.txt
