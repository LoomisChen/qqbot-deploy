#!/usr/bin/env python3
"""Check whether Cloud Assistant sees the instance (agent installed/running)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rc  # noqa: E402


def show(action, extra):
    status, data = rc.call(action, extra)
    print(f"== {action} (HTTP {status}) ==")
    print(json.dumps(data, ensure_ascii=False)[:1200])
    print()


def main() -> int:
    iid = rc.INSTANCE
    show("DescribeInstances", {"RegionId": rc.REGION, "InstanceIds": json.dumps([iid])})
    show("DescribeCloudAssistantStatus", {
        "RegionId": rc.REGION, "InstanceId.1": iid,
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
