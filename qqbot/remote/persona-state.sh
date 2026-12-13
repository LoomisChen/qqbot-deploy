echo "=== persona_overrides.json ==="
cat /opt/qqbot-bot/data/persona_overrides.json 2>/dev/null || echo "(空)"
echo
echo "=== personas.json ==="
cat /opt/qqbot-bot/personas.json
echo
echo "=== 最近日志 ==="
docker logs --tail 12 qqbot-group 2>&1 | tr -d "\r"