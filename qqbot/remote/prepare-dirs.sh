#!/bin/sh
# 确保远端配置目录存在（部署人设卡前调用）
mkdir -p /opt/qqbot-bot/data/personas
chmod 755 /opt/qqbot-bot/data /opt/qqbot-bot/data/personas 2>/dev/null || true
ls -ld /opt/qqbot-bot/data /opt/qqbot-bot/data/personas
