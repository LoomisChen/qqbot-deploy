"""Check which QQ message events this qq-botpy build actually supports."""

import pathlib

import botpy

PKG = pathlib.Path(botpy.__file__).parent
NEEDLES = ("GROUP_AT_MESSAGE_CREATE", "C2C_MESSAGE_CREATE", "group_at_message_create",
           "c2c_message_create", "public_messages", "is_sandbox")


def main():
    print("VALID_FLAGS:", sorted(botpy.Intents.VALID_FLAGS))
    print("public_messages doc:", (botpy.Intents.public_messages.__doc__ or "").strip())
    print()
    for needle in NEEDLES:
        hits = []
        for path in PKG.rglob("*.py"):
            try:
                for i, line in enumerate(path.read_text("utf-8", "ignore").splitlines(), 1):
                    if needle in line:
                        hits.append(f"{path.relative_to(PKG)}:{i}: {line.strip()[:110]}")
            except OSError:
                continue
        print(f"--- {needle} ({len(hits)} hits) ---")
        for h in hits[:6]:
            print("   ", h)


if __name__ == "__main__":
    main()
