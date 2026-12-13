#!/bin/sh
# 一键写入配置并重启机器人
# 用法: ./setup.sh <QQ_APPID> <QQ_SECRET> <LLM_API_KEY> [MODEL] [BASE_URL]
set -e

if [ $# -lt 3 ]; then
  echo "用法: $0 <QQ_APPID> <QQ_SECRET> <LLM_API_KEY> [MODEL] [BASE_URL]" >&2
  echo "示例: $0 102xxxxx abcdef012345 sk-xxxxxxxx qwen-plus" >&2
  exit 1
fi

APPID=$1
SECRET=$2
KEY=$3
MODEL=${4:-qwen-plus}
BASE=${5:-https://dashscope.aliyuncs.com/compatible-mode/v1}

cd /opt/qqbot-bot

cat > .env <<EOF
QQ_APPID=$APPID
QQ_SECRET=$SECRET
API_KEY=$KEY
BASE_URL=$BASE
MODEL=$MODEL
QQ_SANDBOX=true
SYSTEM_PROMPT=你是一个友好、简洁的中文助手，回答控制在 300 字以内。
MAX_HISTORY=12
EOF
chmod 600 .env

docker compose up -d --force-recreate
sleep 8
echo "----- 日志 -----"
docker compose logs --tail 20 --no-color
