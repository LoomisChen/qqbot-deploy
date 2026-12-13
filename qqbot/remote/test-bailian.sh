#!/bin/sh
KEY="${API_KEY:?export API_KEY first}"
D=https://dashscope.aliyuncs.com

echo "=== A. 兼容模式 /models ==="
curl -s --max-time 20 -w '\n[http=%{http_code}]\n' "$D/compatible-mode/v1/models" \
  -H "Authorization: Bearer $KEY" | head -c 600

echo
echo "=== B. 兼容模式 chat (qwen-plus) ==="
curl -s --max-time 40 -w '\n[http=%{http_code}]\n' "$D/compatible-mode/v1/chat/completions" \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d '{"model":"qwen-plus","messages":[{"role":"user","content":"只回复两个字：pong"}],"max_tokens":16}' | head -c 600

echo
echo "=== C. 原生 DashScope 生成接口 ==="
curl -s --max-time 40 -w '\n[http=%{http_code}]\n' "$D/api/v1/services/aigc/text-generation/generation" \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d '{"model":"qwen-plus","input":{"messages":[{"role":"user","content":"hi"}]},"parameters":{"max_tokens":16}}' | head -c 600
