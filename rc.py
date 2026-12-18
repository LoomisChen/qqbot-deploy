#!/usr/bin/env python3
"""Run shell commands on an ECS instance through Cloud Assistant (RPC signature V1).

Credentials are read from ~/.workbench/config.json (profile "default"), or from
ALIBABA_CLOUD_ACCESS_KEY_ID / ALIBABA_CLOUD_ACCESS_KEY_SECRET / _SECURITY_TOKEN.

  python rc.py --script-file deploy.sh          # run a local script, wait, print output
  python rc.py --cmd "df -h /"                  # run an inline command
  python rc.py --cmd "..." --timeout 60 --no-wait   # fire and return InvokeId
  python rc.py --poll <InvokeId>                # fetch result later
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

ENDPOINT = "https://ecs.aliyuncs.com/"
VERSION = "2014-05-26"
def _load_instance() -> str:
    """Target instance id, kept OUT of the repo.

    Order: env DSH_ECS_INSTANCE > gitignored secrets/ecs_instance.txt > redacted placeholder.
    `tools/privacy_check.py` rejects real `i-bp...` ids in tracked files, so only the
    placeholder may live here.
    """
    value = os.environ.get("DSH_ECS_INSTANCE", "").strip()
    if value:
        return value
    try:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "secrets", "ecs_instance.txt")
        with open(path, encoding="utf-8") as fh:
            value = fh.read().strip().splitlines()[0].strip()
        if value:
            return value
    except (OSError, IndexError):
        pass
    return "i-xxxxxxxxxxxxxxxxx"


INSTANCE = _load_instance()
REGION = os.environ.get("DSH_ECS_REGION", "cn-hangzhou")


def percent_encode(value) -> str:
    return (urllib.parse.quote(str(value), safe="")
            .replace("+", "%20").replace("*", "%2A").replace("%7E", "~"))


def load_creds():
    ak = os.environ.get("ALIBABA_CLOUD_ACCESS_KEY_ID")
    sk = os.environ.get("ALIBABA_CLOUD_ACCESS_KEY_SECRET")
    tok = os.environ.get("ALIBABA_CLOUD_SECURITY_TOKEN")
    if ak and sk:
        return ak, sk, tok
    cfg_path = os.path.expanduser("~/.workbench/config.json")
    with open(cfg_path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    prof = cfg["profiles"][cfg.get("current", "default")]
    return prof["access_key_id"], prof["access_key_secret"], None


def call(action, extra, timeout=60):
    ak, sk, token = load_creds()
    params = {
        "AccessKeyId": ak,
        "Action": action,
        "Format": "JSON",
        "RegionId": REGION,
        "SignatureMethod": "HMAC-SHA1",
        "SignatureNonce": str(uuid.uuid4()),
        "SignatureVersion": "1.0",
        "Timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "Version": VERSION,
    }
    if token:
        params["SecurityToken"] = token
    params.update(extra)
    canonical = "&".join(f"{percent_encode(k)}={percent_encode(params[k])}" for k in sorted(params))
    string_to_sign = "POST&" + percent_encode("/") + "&" + percent_encode(canonical)
    params["Signature"] = base64.b64encode(hmac.new(
        (sk + "&").encode(), string_to_sign.encode(), hashlib.sha1).digest()).decode()
    body = "&".join(f"{percent_encode(k)}={percent_encode(v)}" for k, v in params.items()).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw, status = resp.read().decode("utf-8", "replace"), resp.status
    except urllib.error.HTTPError as exc:
        raw, status = exc.read().decode("utf-8", "replace"), exc.code
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise SystemExit(f"HTTP {status} non-JSON: {raw[:800]}")
    return status, data


def invoke(script, timeout):
    status, data = call("RunCommand", {
        "InstanceId.1": INSTANCE,
        "Type": "RunShellScript",
        "CommandContent": base64.b64encode(script.encode()).decode(),
        "ContentEncoding": "Base64",
        "Timeout": str(timeout),
        "WorkingDir": "/root",
    })
    if status != 200 or "InvokeId" not in data:
        raise SystemExit(f"RunCommand failed HTTP {status}: {json.dumps(data, ensure_ascii=False)[:1500]}")
    return data["InvokeId"]


def fetch(invoke_id):
    status, data = call("DescribeInvocationResults", {
        "InstanceId.1": INSTANCE,
        "InvokeId": invoke_id,
    })
    if status != 200:
        return "Unknown", -1, f"HTTP {status}: {json.dumps(data, ensure_ascii=False)[:800]}"
    res = (data.get("Invocation") or {}).get("InvocationResults", {}).get("InvocationResult") or []
    if not res:
        return "Pending", -1, ""
    r = res[0]
    out = r.get("Output", "")
    if r.get("OutputEncoding", "Base64") == "Base64" and out:
        try:
            out = base64.b64decode(out).decode("utf-8", "replace")
        except Exception:
            pass
    return r.get("InvocationStatus", "?"), r.get("ExitCode", -1), out


def wait(invoke_id, budget):
    deadline = time.time() + budget
    delay = 1.0
    while time.time() < deadline:
        st, code, out = fetch(invoke_id)
        if st in ("Success", "Failed", "Timeout", "Cancelled"):
            return st, code, out
        time.sleep(delay)
        delay = min(delay * 1.5, 4.0)
    return st, code, out


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--cmd")
    g.add_argument("--script-file")
    g.add_argument("--poll")
    ap.add_argument("--timeout", type=int, default=120, help="remote command timeout (s)")
    ap.add_argument("--budget", type=int, default=180, help="local wait budget (s)")
    ap.add_argument("--no-wait", action="store_true")
    args = ap.parse_args()

    if args.poll:
        invoke_id = args.poll
    else:
        script = args.cmd if args.cmd else open(args.script_file, encoding="utf-8").read()
        invoke_id = invoke(script, args.timeout)
        if args.no_wait:
            print(f"INVOKE_ID={invoke_id}")
            return 0

    st, code, out = wait(invoke_id, args.budget)
    print(out, end="" if out.endswith("\n") else "\n")
    print(f"[invoke {invoke_id} status={st} exit={code}]")
    return 0 if st == "Success" and code == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
