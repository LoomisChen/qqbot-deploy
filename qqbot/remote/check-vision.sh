echo "=== 图片相关日志 ==="
docker logs qqbot-group 2>&1 | tr -d "\r" | grep -E "图x|image ok|image segment|image http|image fetch|fetch failed|\|pic\]" | tail -12 || echo "(还没遇到图片)"
echo
echo "=== 最近 8 条 ==="
docker logs --tail 8 qqbot-group 2>&1 | tr -d "\r"