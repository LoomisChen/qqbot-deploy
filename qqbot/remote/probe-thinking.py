import json
import time
import urllib.error
import urllib.request

KEY_JSON = "/opt/qqbot-bot/.env.group"


def load_key():
    for line in open(KEY_JSON, encoding="utf-8"):
        if line.startswith("API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("no API_KEY")


KEY = load_key()
BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"

Q = ("一个袋子里有 3 个红球 5 个蓝球，不放回连摸 2 次，两次都是红球的概率是多少？"
     "只给分数和一句解释。")

VARIANTS = [
    ("baseline", {}),
    ("reasoning_effort=high", {"reasoning_effort": "high"}),
    ("reasoning_effort=max", {"reasoning_effort": "max"}),
    ("enable_thinking", {"enable_thinking": True}),
    ("thinking.type=enabled", {"thinking": {"type": "enabled"}}),
    ("thinking.budget=4096", {"thinking": {"type": "enabled", "budget_tokens": 4096}}),
]


def call(model, extra):
    body = {"model": model, "messages": [{"role": "user", "content": Q}],
            "max_tokens": 800, "temperature": 0.3}
    body.update(extra)
    req = urllib.request.Request(BASE + "/chat/completions",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + KEY,
                                          "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            d = json.loads(r.read().decode())
        dt = time.time() - t0
        ch = d["choices"][0]["message"]
        text = (ch.get("content") or "").strip()
        reasoning = ch.get("reasoning_content") or ch.get("reasoning") or ""
        u = d.get("usage", {})
        rt = (u.get("completion_tokens_details") or {}).get("reasoning_tokens")
        return (f"OK {dt:5.1f}s in={u.get('prompt_tokens')} out={u.get('completion_tokens')} "
                f"reason_tok={rt} reasoning_chars={len(reasoning)} | {text[:90]}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            err = json.loads(raw).get("error", {})
            return f"HTTP {e.code} {err.get('code')}: {err.get('message', '')[:110]}"
        except Exception:
            return f"HTTP {e.code} {raw[:110]}"


# model metadata first
try:
    req = urllib.request.Request(BASE + "/models", headers={"Authorization": "Bearer " + KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        models = json.loads(r.read().decode())["data"]
    for m in models:
        if m["id"] in ("qwen4-max", "qwen3.8-flash"):
            print("META", m["id"], json.dumps(m, ensure_ascii=False)[:400])
except Exception as exc:
    print("models meta failed:", exc)

print()
for label, extra in VARIANTS:
    print(f"[{label:24}] {call('qwen4-max', extra)}")
