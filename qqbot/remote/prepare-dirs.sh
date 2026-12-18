#!/bin/sh
# 确保远端配置与模块目录存在（部署前调用）
mkdir -p /opt/qqbot-bot/modules /opt/qqbot-bot/data/personas /opt/qqbot-bot/data/lorebooks /opt/qqbot-bot/data/stickers
chmod 755 /opt/qqbot-bot/modules /opt/qqbot-bot/data /opt/qqbot-bot/data/personas /opt/qqbot-bot/data/lorebooks /opt/qqbot-bot/data/stickers 2>/dev/null || true
ls -ld /opt/qqbot-bot/modules /opt/qqbot-bot/data /opt/qqbot-bot/data/personas /opt/qqbot-bot/data/lorebooks /opt/qqbot-bot/data/stickers
