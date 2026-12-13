#!/bin/sh
KEY="${API_KEY:?export API_KEY first}"
B=https://api.deepseek.com

echo "=== 1. /models ==="
curl -s --max-time 20 "$B/models" -H "Authorization: Bearer $KEY" | head -c 1500
echo
echo
echo "=== 2. chat/completions (deepseek-chat) ==="
curl -s --max-time 60 "$B/chat/completions" \
  -H "Authorization: Bearer $KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"deepseek-chat","messages":[{"role":"user","content":"只回复两个字：pong"}],"max_tokens":20,"temperature":0.7}' \
  | head -c 1200
echo
echo
echo "=== 3. dns/出网 ==="
getent hosts api.deepseek.com | head -3
