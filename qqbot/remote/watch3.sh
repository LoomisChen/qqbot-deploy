echo "=== 最近 25 行日志 ==="
docker logs --tail 25 qqbot-group 2>&1 | tr -d "\r"
echo
echo "=== 搜索相关标记统计 ==="
echo -n "[web] 回复条数: "; docker logs qqbot-group 2>&1 | tr -d "\r" | grep -c "\[web\]" || true
echo
echo "=== 生效配置 ==="
grep -E "^(ENABLE_SEARCH|SEARCH_ON_AT|SEARCH_KEYWORDS|MODEL)=" /opt/qqbot-bot/.env.group