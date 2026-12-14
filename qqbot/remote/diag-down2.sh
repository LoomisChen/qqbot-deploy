#!/bin/sh
echo "===== 现在时间 ====="
date '+%F %T'
echo
echo "===== 带时间戳的最后 30 行（大脑）====="
docker logs -t --tail 30 qqbot-group 2>&1 | tr -d '\r'
echo
echo "===== 最近 10 / 60 分钟收到多少条、回了多少条 ====="
for span in 10m 60m; do
  recv=$(docker logs --since "$span" qqbot-group 2>&1 | grep -c '<- group' || true)
  sent=$(docker logs --since "$span" qqbot-group 2>&1 | grep -c '\-> group' || true)
  echo "  since $span : 收到=$recv 回复=$sent"
done
echo
echo "===== 近 3 小时错误 ====="
docker logs --since 3h qqbot-group 2>&1 | tr -d '\r' | grep -iE "error|traceback|exception|429|401|403|timeout" | tail -15 || echo "  (无)"
echo
echo "===== 容器内进程 / 资源 ====="
docker exec qqbot-group ps -o pid,etime,stat,pcpu,rss,comm 2>/dev/null | head -8
docker stats --no-stream --format '{{.Name}} cpu={{.CPUPerc}} mem={{.MemUsage}}' | grep -E 'qqbot-group|waylay|dsh-agent'
echo
echo "===== 容器到百炼连通性 ====="
docker exec qqbot-group python - <<'PY'
import os, time, urllib.request, json
key = os.environ.get("API_KEY", "")
url = os.environ.get("BASE_URL", "") + "/chat/completions"
body = json.dumps({"model": os.environ.get("MODEL"), "messages": [{"role": "user", "content": "回一个字：好"}], "max_tokens": 8}).encode()
req = urllib.request.Request(url, data=body, method="POST", headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
t0 = time.time()
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode())
        print(f"  LLM OK {time.time()-t0:.1f}s ->", (d["choices"][0]["message"].get("content") or "").strip()[:20])
except Exception as e:
    print("  LLM FAIL:", type(e).__name__, e)
PY
