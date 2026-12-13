"""QQ official-bot LLM bridge.

Connects to the Tencent QQ Open Platform bot gateway (qq-botpy) and answers
group @-mentions and private (C2C) messages with an OpenAI-compatible LLM.

Configuration is entirely via environment variables (see .env.example):
  QQ_APPID / QQ_SECRET   - credentials from q.qq.com (required)
  API_KEY / BASE_URL / MODEL - LLM endpoint (required)
  SYSTEM_PROMPT / MAX_HISTORY / QQ_SANDBOX - optional
"""

import os
import sys

import botpy
from openai import AsyncOpenAI

QQ_APPID = os.getenv("QQ_APPID", "").strip()
QQ_SECRET = os.getenv("QQ_SECRET", "").strip()
API_KEY = os.getenv("API_KEY", "").strip()
BASE_URL = os.getenv("BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1").strip()
MODEL = os.getenv("MODEL", "qwen-plus").strip()
SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT", "你是一个友好、简洁的中文助手，回答控制在 300 字以内。"
).strip()
MAX_HISTORY = int(os.getenv("MAX_HISTORY", "12"))
SANDBOX = os.getenv("QQ_SANDBOX", "true").strip().lower() in ("1", "true", "yes", "on")
MAX_REPLY_CHARS = 1800

llm = AsyncOpenAI(api_key=API_KEY or "sk-not-configured", base_url=BASE_URL)
histories: dict[str, list[dict]] = {}


def build_intents() -> "botpy.Intents":
    """Enable public (group/C2C) events plus guild events where supported.

    botpy.Intents.__init__ takes **kwargs validated against Intents.VALID_FLAGS,
    so passing an unknown flag raises TypeError.
    """
    valid = set(botpy.Intents.VALID_FLAGS)
    kwargs = {"public_messages": True}  # covers on_group_at_message_create / on_c2c_message_create
    for name in ("public_guild_messages", "direct_message"):
        if name in valid:
            kwargs[name] = True
    print(f"[bot] intents enabled: {sorted(kwargs)}", flush=True)
    return botpy.Intents(**kwargs)


def clean_text(text: str) -> str:
    """Strip the <@!123456> mention markers QQ injects into group messages."""
    out, depth = [], 0
    for ch in text or "":
        if ch == "<":
            depth += 1
        elif ch == ">" and depth:
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out).replace("\u200b", "").strip()


async def ask_llm(session_id: str, question: str) -> str:
    history = histories.setdefault(session_id, [])
    history.append({"role": "user", "content": question})
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history[-MAX_HISTORY:]
    try:
        resp = await llm.chat.completions.create(
            model=MODEL, messages=messages, temperature=0.7, timeout=60
        )
        answer = (resp.choices[0].message.content or "").strip()
    except Exception as exc:  # surface the reason to the chat instead of silence
        print(f"[bot] LLM error: {type(exc).__name__}: {exc}", flush=True)
        history.pop()
        return f"（模型调用失败：{type(exc).__name__}）请检查 API_KEY / BASE_URL / MODEL 配置。"

    history.append({"role": "assistant", "content": answer})
    del history[:-MAX_HISTORY]
    return answer or "（模型返回了空内容）"


def chunks(text: str, size: int = MAX_REPLY_CHARS):
    for i in range(0, len(text), size):
        yield text[i:i + size]


class QQBot(botpy.Client):
    async def _answer(self, message, session_id: str, text: str):
        question = clean_text(text)
        if not question:
            return
        print(f"[bot] <- {session_id}: {question[:80]}", flush=True)
        answer = await ask_llm(session_id, question)
        for part in chunks(answer):
            await self._send(message, part)
        print(f"[bot] -> {session_id}: {answer[:80]}", flush=True)

    async def _send(self, message, content: str):
        # GroupMessage / C2CMessage both expose reply(**kwargs)
        await message.reply(content=content)

    async def on_group_at_message_create(self, message):
        await self._answer(message, f"group:{message.group_openid}", message.content)

    async def on_c2c_message_create(self, message):
        await self._answer(message, f"c2c:{message.author.user_openid}", message.content)

    async def on_at_message_create(self, message):
        await self._answer(message, f"guild:{message.channel_id}", message.content)


def main() -> int:
    missing = [k for k, v in
               (("QQ_APPID", QQ_APPID), ("QQ_SECRET", QQ_SECRET), ("API_KEY", API_KEY)) if not v]
    print(
        f"[bot] model={MODEL} base_url={BASE_URL} sandbox={SANDBOX} "
        f"key_set={bool(API_KEY)}",
        flush=True,
    )
    if missing:
        print(f"[bot] MISSING env: {', '.join(missing)} — fill /opt/qqbot/.env "
              "then: docker compose up -d --force-recreate", flush=True)
        return 1
    print("[bot] connecting to QQ Open Platform gateway...", flush=True)
    client = QQBot(intents=build_intents(), is_sandbox=SANDBOX)
    client.run(appid=QQ_APPID, secret=QQ_SECRET)
    return 0


if __name__ == "__main__":
    sys.exit(main())
