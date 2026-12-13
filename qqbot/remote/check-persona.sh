echo "=== 容器内看到的 personas.json ==="
docker exec qqbot-group ls -l --time-style=+%H:%M:%S /app/personas.json
docker exec qqbot-group head -c 120 /app/personas.json; echo
echo
echo "=== 日志（是否已热重载）==="
docker logs --tail 8 qqbot-group 2>&1 | tr -d "\r"