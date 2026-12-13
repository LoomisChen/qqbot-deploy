import json
import os
import time
import urllib.error
import urllib.request

KEY = os.environ.get("API_KEY", "")
BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"

QUESTION = [
    {"role": "system", "content": "你是QQ群里的普通成员。回答简短，不超过80字。"},
    {"role": "user", "content": "今天的杭州天气怎么样？今天有什么科技新闻？"},
]


def call(model, extra):
    body = {"model": model, "messages": QUESTION, "temperature": 0.7}
    body.update(extra)
    data = json.dumps(body).encode()
    r = urllib.request.Request(BASE + "/chat/completions", data=data, method="POST",
                               headers={"Authorization": "Bearer " + KEY,
                                        "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            d = json.loads(resp.read().decode())
            dt = time.time() - t0
            msg = d["choices"][0]["message"]
            text = (msg.get("content") or "").strip()
            extra_keys = [k for k in d.keys() if k not in ("id", "object", "created", "model", "choices", "usage")]
            return resp.status, dt, text, extra_keys, d.get("usage", {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            err = json.loads(raw).get("error", {})
            return exc.code, time.time() - t0, f"{err.get('code')} | {err.get('message')[:150]}", [], {}
        except Exception:
            return exc.code, time.time() - t0, raw[:150], [], {}


print("=== 1. 不联网（基线）===")
st, dt, text, keys, usage = call("qwen3.8-flash", {})
print(f"http={st} {dt:.1f}s -> {text[:300]}")
print(f"usage={usage} extra_fields={keys}")
print()

print("=== 2. enable_search=true ===")
st, dt, text, keys, usage = call("qwen3.8-flash", {"enable_search": True})
print(f"http={st} {dt:.1f}s -> {text[:300]}")
print(f"usage={usage} extra_fields={keys}")
print()

print("=== 3. enable_search + 强制搜索 + 返回来源 ===")
st, dt, text, keys, usage = call("qwen3.8-flash", {
    "enable_search": True,
    "search_options": {"forced_search": True, "enable_source": True, "enable_citation": True},
})
print(f"http={st} {dt:.1f}s -> {text[:300]}")
print(f"usage={usage} extra_fields={keys}")
