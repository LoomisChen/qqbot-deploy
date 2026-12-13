"""Deeper introspection: Intents fields and Client.run signature."""

import inspect

import botpy


def show(label, obj):
    try:
        src = inspect.getsource(obj)
    except Exception as exc:
        src = f"<source unavailable: {exc}>"
    print(f"===== {label} =====")
    print(src)
    print()


def main():
    print("Intents class dict keys:",
          sorted(k for k in vars(botpy.Intents) if not k.startswith("__")))
    show("Intents.__init__", botpy.Intents.__init__)
    show("Client.run", botpy.Client.run)
    show("Client.__init__", botpy.Client.__init__)


if __name__ == "__main__":
    main()
