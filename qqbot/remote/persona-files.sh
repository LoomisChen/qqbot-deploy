echo "=== /opt/qqbot-bot/data ==="
find /opt/qqbot-bot/data -maxdepth 2 -printf "%y %10s %p\n" 2>/dev/null | sort -k3 || echo "(无 data 目录)"
echo
echo "=== personas 库（前几行）==="
for f in /opt/qqbot-bot/data/personas/*.md; do [ -f "$f" ] || continue; echo "--- $f ---"; head -4 "$f"; done 2>/dev/null || echo "(无 md 人设卡)"
echo
echo "=== persona_overrides.json ==="
head -c 600 /opt/qqbot-bot/data/persona_overrides.json 2>/dev/null || echo "(无 overrides)"
echo
echo
echo "=== 容器内 /app 挂载 ==="
docker inspect qqbot-group --format '{{range .Mounts}}{{.Source}} -> {{.Destination}} ({{.Mode}}){{println}}{{end}}'