"""Deterministic guard check + 20-message density run."""
import asyncio

import onebot_bot as B

MSGS = [
    "今天好困啊", "帮我看看这段代码为啥报错", "周末去哪玩好", "你怎么这么慢",
    "老板又让我加班", "推荐个游戏", "在吗", "这方案靠谱吗",
    "中午吃啥", "周末想请大家吃饭", "这游戏打折多少钱", "帮我订个餐厅",
    "你好慢啊", "在忙吗", "借我点钱呗", "你觉得我行吗",
    "睡了吗", "这题怎么做", "我好无聊", "陪我说说话",
]
WORDS = ("哼", "本小姐", "好呀好呀", "奶茶", "团购", "券")


def check_guard():
    print("== 确定性检查 ==")
    cases = [
        (["哼，困成这样"], "哼"),
        (["本小姐来也"], "本小姐"),
        (["请你喝奶茶"], "奶茶"),
        (["代码贴来", "走起"], None),
    ]
    for replies, expect in cases:
        B.recent_replies["group:T"] = list(replies)
        hint = B.avoid_hint("group:T")
        ok = (expect in hint) if expect else (hint == "")
        print(f"  {'OK ' if ok else 'BAD'} recent={replies} -> {hint[:60]!r}")
    B.recent_replies.pop("group:T", None)
    print()


async def run():
    prompt = (B.load_personas().get("default") or {}).get("prompt") or B.SYSTEM_PROMPT
    key = "group:100000001"
    counts = {w: 0 for w in WORDS}
    guarded = 0
    for i, msg in enumerate(MSGS, 1):
        sp = prompt
        hint = B.avoid_hint(key)
        if hint:
            sp += "\n" + hint
            guarded += 1
        r = await B.llm.chat.completions.create(
            model=B.MODEL,
            messages=[{"role": "system", "content": sp},
                      {"role": "user", "content": f"群聊记录：\n阿强: {msg}\n\n"
                                                  f"现在轮到你以「千问」的身份在群里说一句。"}],
            temperature=0.75,
            timeout=90,
        )
        ans = (r.choices[0].message.content or "").strip()
        B.remember_reply(key, ans)
        for w in WORDS:
            if w in ans:
                counts[w] += 1
        mark = "哼" if "哼" in ans else "  "
        print(f"{i:2}. {mark} {ans[:56]}")
    n = len(MSGS)
    print()
    print(f"guarded {guarded}/{n} 次")
    print("  ".join(f"{w}={counts[w]}/{n}" for w in WORDS))


check_guard()
asyncio.run(run())
