import json
import os
import time
import urllib.error
import urllib.request

KEY = os.environ.get("API_KEY", "")
BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"

PROMPT = [
    {"role": "system", "content": "你是QQ群里的普通成员，网名叫小无。说话简短口语化，不要自称AI，不超过60字。"},
    {"role": "user", "content": "群聊记录：\n阿强: 今天午饭吃啥\n小美: 我想吃火锅\n\n请接着聊一句。"},
]


def call(model):
    body = json.dumps({"model": model, "messages": PROMPT,
                       "temperature": 0.9}).encode()
    r = urllib.request.Request(BASE + "/chat/completions", data=body, method="POST",
                               headers={"Authorization": "Bearer " + KEY,
                                        "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(r, timeout=90) as resp:
            d = json.loads(resp.read().decode())
            dt = time.time() - t0
            msg = d["choices"][0]["message"]
            usage = d.get("usage", {})
            return (resp.status, dt, (msg.get("content") or "").strip(),
                    usage.get("prompt_tokens"), usage.get("completion_tokens"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            err = json.loads(raw).get("error", {})
            return exc.code, time.time() - t0, f"{err.get('code')} | {err.get('message')[:120]}", 0, 0
        except Exception:
            return exc.code, time.time() - t0, raw[:120], 0, 0


for model in ["qwen3.8-flash", "qwen4-max"]:
    for attempt in (1, 2):
        st, dt, content, pin, pout = call(model)
        print(f"[{model}] try{attempt} http={st} {dt:.1f}s tokens={pin}/{pout} -> {content[:120]}")
        time.sleep(2)
