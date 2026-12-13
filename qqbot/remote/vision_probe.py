"""Probe whether the allowed Bailian models can read images (vision input)."""
import base64
import os
import json
import urllib.error
import urllib.request

KEY = os.environ.get("API_KEY", "")
BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"
IMG = "vision-test.png"

b64 = base64.b64encode(open(IMG, "rb").read()).decode()
data_uri = "data:image/png;base64," + b64

QUESTION = "图里有什么？把图里的文字逐字读出来，并说出有哪些形状和颜色。不超过60字。"


def call(model):
    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": data_uri}},
                {"type": "text", "text": QUESTION},
            ],
        }],
        "max_tokens": 200,
    }
    r = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(body).encode(),
                               method="POST",
                               headers={"Authorization": "Bearer " + KEY,
                                        "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=90) as resp:
            d = json.loads(resp.read().decode())
            u = d.get("usage", {})
            return resp.status, (d["choices"][0]["message"].get("content") or "").strip(), u
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            err = json.loads(raw).get("error", {})
            return exc.code, f"{err.get('code')} | {err.get('message')[:180]}", {}
        except Exception:
            return exc.code, raw[:180], {}


for model in ["qwen3.8-flash", "qwen4-max"]:
    st, txt, usage = call(model)
    print(f"[{model}] http={st} usage={usage.get('prompt_tokens')} -> {txt}")
