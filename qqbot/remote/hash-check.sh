#!/bin/sh
# 校验「服务器上的部署文件」与「仓库里提交的文件」是否一致。
# 用法：python rc.py --script-file qqbot/remote/hash-check.sh
# 然后把输出与本机 sha256 对比（PowerShell）：
#   Get-FileHash qqbot\bot\onebot_bot.py -Algorithm SHA256
sha256sum \
  /opt/qqbot-bot/onebot_bot.py \
  /opt/qqbot-bot/personas.json \
  /opt/qqbot-bot/docker-compose.group.yml \
  /opt/qqbot-bot/docker-compose.waylay.yml 2>/dev/null

echo "--- 容器状态 ---"
docker ps --format '{{.Names}} | {{.Status}}' | grep -E 'waylay|qqbot-group' || echo "(未运行)"
echo "--- 生效配置摘要 ---"
docker exec qqbot-group sh -c 'grep -E "^(MODEL|ENABLE_SEARCH|ENABLE_VISION|OWNER_QQ)=" /app/.env.group 2>/dev/null || true' 2>/dev/null || true
