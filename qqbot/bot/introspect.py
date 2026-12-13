"""Introspection helper: confirms the qq-botpy API surface used by bot.py."""

import inspect

import botpy


def main():
    print("botpy version:", getattr(botpy, "__version__", "unknown"))
    print("Intents params:", sorted(inspect.signature(botpy.Intents.__init__).parameters))

    from botpy.api import BotAPI

    print("BotAPI message methods:", sorted(m for m in dir(BotAPI) if "message" in m))

    from botpy.message import BaseMessage, C2CMessage, GroupMessage

    print("GroupMessage attrs:",
          sorted(a for a in dir(GroupMessage) if not a.startswith("_")))
    print("C2CMessage attrs:",
          sorted(a for a in dir(C2CMessage) if not a.startswith("_")))
    print("BaseMessage has reply:", hasattr(BaseMessage, "reply"))
    print("Client.run sig:", inspect.signature(botpy.Client.run))


if __name__ == "__main__":
    main()
