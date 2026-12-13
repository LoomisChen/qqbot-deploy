#!/usr/bin/env python3
"""Call Alibaba Cloud ECS DescribeCloudAssistantStatus (RPC signature V1, HMAC-SHA1).

Secret is never taken from argv by default: use --access-key-secret-stdin or the
ALIBABA_CLOUD_ACCESS_KEY_SECRET env var so it does not appear in the process list.

Usage:
  python ecs_cas.py --region cn-hangzhou --instance-id i-xxxxxxxxxxxxxxxxx
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

ENDPOINT = "https://ecs.aliyuncs.com/"
API_VERSION = "2014-05-26"


def percent_encode(value: str) -> str:
    # Alibaba Cloud RPC encoding: RFC3986, space as %20, '*' as %2A, '~' left as-is
    encoded = urllib.parse.quote(str(value), safe="")
    return encoded.replace("+", "%20").replace("*", "%2A").replace("%7E", "~")


def sign(params: dict, secret: str, method: str = "GET") -> str:
    canonical = "&".join(
        f"{percent_encode(k)}={percent_encode(params[k])}" for k in sorted(params)
    )
    string_to_sign = f"{method}&{percent_encode('/')}&{percent_encode(canonical)}"
    digest = hmac.new(
        (secret + "&").encode("utf-8"), string_to_sign.encode("utf-8"), hashlib.sha1
    ).digest()
    return base64.b64encode(digest).decode("utf-8")


def build_url(action: str, ak_id: str, secret: str, region: str,
              instance_ids: list, sts_token: str = None) -> str:
    params = {
        "AccessKeyId": ak_id,
        "Action": action,
        "Format": "JSON",
        "RegionId": region,
        "SignatureMethod": "HMAC-SHA1",
        "SignatureNonce": str(uuid.uuid4()),
        "SignatureVersion": "1.0",
        "Timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "Version": API_VERSION,
    }
    if sts_token:
        params["SecurityToken"] = sts_token
    for idx, iid in enumerate(instance_ids, start=1):
        params[f"InstanceId.{idx}"] = iid
    params["Signature"] = sign(params, secret)
    query = "&".join(f"{percent_encode(k)}={percent_encode(v)}" for k, v in params.items())
    return ENDPOINT + "?" + query


def main() -> int:
    ap = argparse.ArgumentParser(description="ECS DescribeCloudAssistantStatus")
    ap.add_argument("--region", required=True)
    ap.add_argument("--instance-id", required=True, action="append", dest="instance_ids")
    ap.add_argument("--access-key-id", default=os.environ.get("ALIBABA_CLOUD_ACCESS_KEY_ID"))
    ap.add_argument("--access-key-secret-stdin", action="store_true",
                    help="read the secret from stdin (preferred)")
    ap.add_argument("--access-key-secret", default=None, help="avoid: leaks into process list")
    args = ap.parse_args()

    ak_id = args.access_key_id
    if not ak_id:
        print("ERROR: no AccessKeyId (pass --access-key-id or set ALIBABA_CLOUD_ACCESS_KEY_ID)",
              file=sys.stderr)
        return 2

    if args.access_key_secret_stdin:
        secret = sys.stdin.read().strip()
    else:
        secret = args.access_key_secret or os.environ.get("ALIBABA_CLOUD_ACCESS_KEY_SECRET")
    if not secret:
        print("ERROR: no AccessKeySecret (--access-key-secret-stdin or "
              "ALIBABA_CLOUD_ACCESS_KEY_SECRET)", file=sys.stderr)
        return 2

    token = os.environ.get("ALIBABA_CLOUD_SECURITY_TOKEN")
    url = build_url("DescribeCloudAssistantStatus", ak_id, secret, args.region,
                    args.instance_ids, token)

    print(f"GET DescribeCloudAssistantStatus region={args.region} "
          f"instances={','.join(args.instance_ids)}", file=sys.stderr)
    try:
        with urllib.request.urlopen(url, timeout=45) as resp:
            body = resp.read().decode("utf-8", "replace")
            status = resp.status
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        status = exc.code
    except Exception as exc:  # network/DNS/TLS
        print(f"NETWORK_ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 5

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        print(f"HTTP {status} non-JSON body:\n{body[:2000]}", file=sys.stderr)
        return 1

    print(json.dumps(data, indent=2, ensure_ascii=False))
    if status != 200 or data.get("Code"):
        return 4 if "AccessKey" in json.dumps(data) or "Forbidden" in json.dumps(data) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
