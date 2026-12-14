#!/usr/bin/env python3
"""List ECS instances in the configured region (to see what still exists)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rc  # noqa: E402


def main() -> int:
    status, data = rc.call("DescribeInstances", {
        "RegionId": rc.REGION, "PageSize": "50", "PageNumber": "1",
    })
    if status != 200:
        print(f"HTTP {status}: {json.dumps(data, ensure_ascii=False)[:600]}")
        return 1
    instances = (data.get("Instances") or {}).get("Instance") or []
    print(f"region {rc.REGION}: {len(instances)} instance(s)")
    for inst in instances:
        ips = (inst.get("PublicIpAddress") or {}).get("IpAddress") or []
        eips = (inst.get("EipAddress") or {}).get("IpAddress", "")
        print(f"  {inst.get('InstanceId')}  {inst.get('Status'):10s}  "
              f"{inst.get('InstanceName', ''):24s}  public={','.join(ips) or eips or '-'}  "
              f"created={inst.get('CreationTime')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
