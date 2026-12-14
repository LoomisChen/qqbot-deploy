"""Read-only probe: 群里 @我 帮助/状态 走的是不是新逻辑（不真发消息）。"""
import asyncio
import json
import sys

sys.path.insert(0, "/app")
import onebot_bot as bot  # noqa: E402


class W:
    def __init__(self):
        self.sent = []

    async def send_str(self, payload):
        self.sent.append(json.loads(payload))

    def texts(self):
        return [m["params"]["message"][0]["data"]["text"] for m in self.sent
                if m.get("action") == "send_group_msg"]


def ev(text, owner=True):
    return {"post_type": "message", "message_type": "group", "group_id": 100000001,
            "user_id": 100000009 if owner else 10001,
            "sender": {"nickname": "老板"},
            "message": [{"type": "at", "data": {"qq": "100000010"}},
                        {"type": "text", "data": {"text": " " + text}}]}


async def main():
    bot.self_id = 100000010
    for label, text, owner in (("帮助", "帮助", True), ("状态", "状态", True),
                               ("非主人@帮助", "帮助", False)):
        w = W()
        await bot.handle_event(w, ev(text, owner))
        out = w.texts()
        print(f"--- {label} ---")
        print(out[0][:160] if out else "(没有回复)")
    print("PROBE_OK")


asyncio.run(main())
