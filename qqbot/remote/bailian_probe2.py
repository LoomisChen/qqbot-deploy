import json
import os
import time
import urllib.error
import urllib.request

KEY = os.environ.get("API_KEY", "")
BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def call(model):
    body = json.dumps({"model": model,
                       "messages": [{"role": "user", "content": "只回复两个字：pong"}],
                       "max_tokens": 16}).encode()
    r = urllib.request.Request(BASE + "/chat/completions", data=body, method="POST",
                               headers={"Authorization": "Bearer " + KEY,
                                        "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=40) as resp:
            d = json.loads(resp.read().decode())
            return resp.status, d["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            err = json.loads(raw).get("error", {})
            return exc.code, f"{err.get('code')} | {err.get('message')[:110]}"
        except Exception:
            return exc.code, raw[:110]


for model in ["qwen-turbo", "qwen-turbo-latest", "qwen-long", "qwen-max", "qwen-plus-latest"]:
    st, msg = call(model)
    print(f"[{model}] http={st} -> {msg}")
    time.sleep(6)
