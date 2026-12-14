import asyncio

import onebot_bot as B


async def main():
    groups = await B.fetch_group_list()
    B.known_groups.update(groups)
    print(f"fetch_group_list -> {len(groups)} 个群")
    print()
    print("--- 状态输出 ---")
    print(B.admin_status())
    print()
    print("--- 群列表输出 ---")
    print(B.handle_admin_command("群列表"))


asyncio.run(main())
