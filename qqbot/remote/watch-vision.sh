#!/bin/sh
# wait up to ~2 min for a real group image, then report what happened
for i in 1 2 3 4 5 6; do
  hits=$(docker logs qqbot-group 2>&1 | tr -d '\r' | grep -cE "图x|image ok|image segment|image http|image fetch" || true)
  if [ "$hits" -gt 0 ]; then
    echo "在 $(($i * 20)) 秒内出现图片事件"
    break
  fi
  sleep 20
done
echo "=== 图片相关日志 ==="
docker logs qqbot-group 2>&1 | tr -d '\r' | grep -E "图x|image ok|image segment|image http|image fetch|\|pic\]" | tail -12 || echo "(暂无)"
echo
echo "=== 最近 10 条 ==="
docker logs --tail 10 qqbot-group 2>&1 | tr -d '\r'
