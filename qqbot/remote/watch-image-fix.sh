#!/bin/sh
echo "=== 等新图片，最多 3 分钟 ==="
for i in $(seq 1 18); do
  hit=$(docker logs --since 10m qqbot-group 2>&1 | grep -c "image ok" || true)
  if [ "$hit" -gt 0 ]; then break; fi
  sleep 10
done
echo "=== 最近的图片处理日志（含尺寸）==="
docker logs --since 10m qqbot-group 2>&1 | tr -d '\r' | grep -E "image ok|image too big|image http|image fetch|\|pic\]" | tail -8 || echo "(这段时间没有图片)"
echo
echo "=== 容器状态 ==="
docker ps --format '{{.Names}} | {{.Status}}' | grep -E 'waylay|qqbot-group'
