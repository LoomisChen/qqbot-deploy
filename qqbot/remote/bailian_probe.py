import json
import os
import urllib.error
import urllib.request

KEY = os.environ.get("API_KEY", "")
BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def req(path, payload=None):
    url = BASE + path
    data = json.dumps(payload).encode() if payload else None
    r = urllib.request.Request(url, data=data, method="POST" if data else "GET",
                               headers={"Authorization": f"Bearer {KEY}",
                                        "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=40) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


st, body = req("/models")
ids = []
if st == 200:
    ids = [m["id"] for m in json.loads(body).get("data", [])]
print(f"models http={st} count={len(ids)}")
print("all ids:", ", ".join(ids))
print()

candidates = ["qwen-plus", "qwen-turbo"]
for extra in ids:
    if extra not in candidates and len(candidates) < 5:
        candidates.append(extra)

for model in candidates:
    st, body = req("/chat/completions", {
        "model": model,
        "messages": [{"role": "user", "content": "只回复两个字：pong"}],
        "max_tokens": 16,
    })
    snippet = body[:220].replace("\n", " ")
    print(f"[{model}] http={st} {snippet}")
