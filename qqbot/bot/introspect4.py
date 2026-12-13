"""Confirm Client.start / reply signatures before finalising bot.py."""

import inspect

import botpy
from botpy.message import C2CMessage, GroupMessage


def main():
    print("Client.start:", inspect.signature(botpy.Client.start))
    print()
    print("Client.start source head:")
    src = inspect.getsource(botpy.Client.start)
    print("\n".join(src.splitlines()[:25]))
    print()
    print("GroupMessage.reply:", inspect.signature(GroupMessage.reply))
    print("C2CMessage.reply:", inspect.signature(C2CMessage.reply))


if __name__ == "__main__":
    main()
