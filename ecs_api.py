#!/usr/bin/env python3
"""Generic Alibaba Cloud RPC caller (signature V1, HMAC-SHA1).

Credentials come from env (ALIBABA_CLOUD_ACCESS_KEY_ID /
ALIBABA_CLOUD_ACCESS_KEY_SECRET / ALIBABA_CLOUD_SECURITY_TOKEN) so they never
appear in argv.

Examples:
  python ecs_api.py --region cn-hangzhou --action DescribeInstances --param InstanceId.1=i-bp1xxx
  python ecs_api.py --region cn-hangzhou --action DescribeSecurityGroupAttribute --param SecurityGroupId=sg-xxx
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

ENDPOINT = "https://ecs.aliyuncs.com/"
API_VERSION = "2014-05-26"


def percent_encode(value: str) -> str:
    return (
        urllib.parse.quote(str(value), safe="")
        .replace("+", "%20")
        .replace("*", "%2A")
        .replace("%7E", "~")
    )


def sign(params: dict, secret: str) -> str:
    canonical = "&".join(
        f"{percent_encode(k)}={percent_encode(params[k])}" for k in sorted(params)
    )
    string_to_sign = f"GET&{percent_encode('/')}&{percent_encode(canonical)}"
    return base64.b64encode(
        hmac.new(
            (secret + "&").encode(), string_to_sign.encode(), hashlib.sha1
        ).digest()
    ).decode()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--action", required=True)
    ap.add_argument("--region", required=True)
    ap.add_argument("--param", action="append", default=[], metavar="K=V")
    ap.add_argument("--version", default=API_VERSION)
    args = ap.parse_args()

    ak = os.environ.get("ALIBABA_CLOUD_ACCESS_KEY_ID")
    sk = os.environ.get("ALIBABA_CLOUD_ACCESS_KEY_SECRET")
    token = os.environ.get("ALIBABA_CLOUD_SECURITY_TOKEN")
    if not ak or not sk:
        print("ERROR: ALIBABA_CLOUD_ACCESS_KEY_ID / _SECRET not set", file=sys.stderr)
        return 2

    params = {
        "AccessKeyId": ak,
        "Action": args.action,
        "Format": "JSON",
        "RegionId": args.region,
        "SignatureMethod": "HMAC-SHA1",
        "SignatureNonce": str(uuid.uuid4()),
        "SignatureVersion": "1.0",
        "Timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "Version": args.version,
    }
    if token:
        params["SecurityToken"] = token
    for item in args.param:
        key, _, value = item.partition("=")
        params[key] = value
    params["Signature"] = sign(params, sk)

    url = ENDPOINT + "?" + "&".join(
        f"{percent_encode(k)}={percent_encode(v)}" for k, v in params.items()
    )
    try:
        with urllib.request.urlopen(url, timeout=45) as resp:
            body, status = resp.read().decode("utf-8", "replace"), resp.status
    except urllib.error.HTTPError as exc:
        body, status = exc.read().decode("utf-8", "replace"), exc.code

    try:
        print(json.dumps(json.loads(body), indent=2, ensure_ascii=False))
    except json.JSONDecodeError:
        print(f"HTTP {status}: {body[:1000]}", file=sys.stderr)
        return 1
    return 0 if status == 200 else 1


if __name__ == "__main__":
    sys.exit(main())
