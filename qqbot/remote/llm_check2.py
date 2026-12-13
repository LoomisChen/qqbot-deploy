import os
import time

from openai import OpenAI

client = OpenAI(api_key=os.environ["API_KEY"], base_url=os.environ.get("BASE_URL"))
MODEL = os.environ.get("MODEL", "deepseek-flash")

PROMPT = [
    {"role": "system", "content": "你是QQ群里的普通成员，说话简短口语化，不超过60字。"},
    {"role": "user", "content": "群聊记录：\n阿强: 今天午饭吃啥\n小美: 我想吃火锅\n\n请接着聊一句。"},
]


def run(label, **kw):
    t0 = time.time()
    try:
        r = client.chat.completions.create(model=MODEL, messages=PROMPT, temperature=0.9, **kw)
    except Exception as exc:
        print(f"{label}: ERROR {type(exc).__name__}: {exc}")
        return
    dt = time.time() - t0
    msg = r.choices[0].message
    content = (msg.content or "").strip()
    reasoning = getattr(msg, "reasoning_content", None) or ""
    usage = r.usage
    print(f"{label}: {dt:.1f}s | content={content!r} | reasoning_len={len(reasoning)} "
          f"| tokens in/out={usage.prompt_tokens}/{usage.completion_tokens}")


run("A 默认(带推理)")
run("B max_tokens=200", max_tokens=200)
run("C reasoning_effort=low", reasoning_effort="low")
run("D low+max_tokens=200", reasoning_effort="low", max_tokens=200)
