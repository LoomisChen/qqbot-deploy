import json
import os
import time
import urllib.error
import urllib.request

KEY = os.environ.get("API_KEY", "")
BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"

SYS = ("你是QQ群里的一个普通成员，网名叫小无。说话简短、口语化、自然，像真人聊天，"
       "不要自称AI或助手，不要长篇大论，一般不超过60字。")
USER = "群聊记录：\n群友: 今天杭州天气怎么样\n\n请接着聊一句。"

VARIANTS = [
    ("A 当前线上（forced_search=false）", {"enable_search": True,
                                          "search_options": {"forced_search": False, "enable_source": False}}),
    ("B 只开 enable_search", {"enable_search": True}),
    ("C forced_search=true", {"enable_search": True,
                              "search_options": {"forced_search": True, "enable_source": False}}),
    ("D forced_search=true + 提示词要求用实时结果",
     {"enable_search": True,
      "search_options": {"forced_search": True, "enable_source": False}}),
]

for label, extra in VARIANTS:
    sys_prompt = SYS
    if label.startswith("D"):
        sys_prompt = SYS + "如果上下文中带有实时搜索信息，以它为准，不要凭感觉编造。"
    body = {"model": "qwen3.8-flash",
            "messages": [{"role": "system", "content": sys_prompt},
                         {"role": "user", "content": USER}],
            "temperature": 0.9}
    body.update(extra)
    r = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(body).encode(),
                               method="POST",
                               headers={"Authorization": "Bearer " + KEY,
                                        "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            d = json.loads(resp.read().decode())
            dt = time.time() - t0
            u = d.get("usage", {})
            txt = (d["choices"][0]["message"].get("content") or "").strip()
            print(f"{label}\n   {dt:.1f}s prompt_tokens={u.get('prompt_tokens')} -> {txt[:150]}\n")
    except urllib.error.HTTPError as exc:
        print(f"{label}\n   HTTP {exc.code}: {exc.read().decode()[:200]}\n")
    time.sleep(2)
