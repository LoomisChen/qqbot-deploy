"""Qwen-Agent WebUI served on 0.0.0.0 for public access.

The API key is read from the environment (populated by /opt/qwen-agent/.env).
Works with DashScope (default) or any OpenAI-compatible endpoint.
"""

import os

from qwen_agent.agents import Assistant
from qwen_agent.gui import WebUI

API_KEY = (os.getenv("API_KEY") or os.getenv("DASHSCOPE_API_KEY") or "").strip()
MODEL = os.getenv("MODEL", "qwen-plus").strip()
BASE_URL = os.getenv(
    "BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"
).strip()
PORT = int(os.getenv("PORT", "8080"))
SYSTEM_MESSAGE = os.getenv("SYSTEM_MESSAGE", "You are a helpful assistant.").strip()

if not API_KEY:
    print(
        "[qwen-agent] WARNING: no API key configured.\n"
        "            Edit /opt/qwen-agent/.env (set API_KEY=sk-xxxx),\n"
        "            then run: cd /opt/qwen-agent && docker compose up -d --force-recreate",
        flush=True,
    )

bot = Assistant(
    llm={
        "model": MODEL,
        "model_server": BASE_URL,
        "api_key": API_KEY or "sk-not-configured",
        "generate_cfg": {"top_p": 0.8},
    },
    system_message=SYSTEM_MESSAGE,
    function_list=[],
)

if __name__ == "__main__":
    print(
        f"[qwen-agent] model={MODEL} base_url={BASE_URL} port={PORT} "
        f"key_set={bool(API_KEY)}",
        flush=True,
    )
    WebUI(
        bot,
        {
            "input.placeholder": "输入消息，按回车发送…",
            "user.name": "user",
        },
    ).run(server_name="0.0.0.0", server_port=PORT, share=False)
