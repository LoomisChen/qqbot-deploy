#!/bin/sh
# 把服务器上的人设卡打包成 gzip+base64，便于本地还原（Cloud Assistant 输出有上限）
cd /opt/qqbot-bot/data/personas || exit 1
echo "FILES_BEGIN"
tar czf - *.md 2>/dev/null | base64 -w0
echo
echo "FILES_END"
