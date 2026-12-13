#!/bin/sh
# 写入大模型 Key 并启动群聊大脑
# 用法: ./setup-group.sh <LLM_API_KEY> [MODEL] [REPLY_PROB]
set -e

if [ $# -lt 1 ]; then
  echo "用法: $0 <LLM_API_KEY> [MODEL] [REPLY_PROB]" >&2
  echo "示例: $0 sk-xxxxxxxx qwen-plus 0.15" >&2
  exit 1
fi

KEY=$1
MODEL=${2:-qwen-plus}
PROB=${3:-0.15}

cd /opt/qqbot-bot
if [ ! -f .env.group ]; then
  echo "缺少 .env.group" >&2
  exit 1
fi

sed -i "s|^API_KEY=.*|API_KEY=$KEY|" .env.group
sed -i "s|^MODEL=.*|MODEL=$MODEL|" .env.group
sed -i "s|^REPLY_PROB=.*|REPLY_PROB=$PROB|" .env.group
chmod 600 .env.group

docker compose -f docker-compose.group.yml up -d --force-recreate
sleep 6
echo "----- 群聊大脑日志 -----"
docker compose -f docker-compose.group.yml logs --tail 15 --no-color
