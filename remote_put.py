#!/usr/bin/env python3
"""Upload one local file to the ECS instance through Cloud Assistant, chunked.

Aliyun caps the command content per RunCommand call, so the gzip+base64 payload
is split into several `cat >>` calls, then decoded in one final call.

  python remote_put.py <local-path> <remote-path> [--mode 644]
"""

import argparse
import base64
import gzip
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rc  # noqa: E402

CHUNK = 6000
TMP = "/tmp/_dsh_upload.b64"


def run(script: str, timeout: int = 60) -> tuple[str, int, str]:
    invoke_id = rc.invoke(script, timeout)
    return rc.wait(invoke_id, 180)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("local")
    ap.add_argument("remote")
    ap.add_argument("--mode", default="644")
    ap.add_argument("--backup", action="store_true", help="cp remote to .bak-<ts> first")
    args = ap.parse_args()

    raw = open(args.local, "rb").read()
    payload = base64.b64encode(gzip.compress(raw, 9)).decode()
    md5 = hashlib.md5(raw).hexdigest()
    chunks = [payload[i:i + CHUNK] for i in range(0, len(payload), CHUNK)]
    print(f"local {args.local}: {len(raw)} B, gz+b64 {len(payload)} chars, "
          f"{len(chunks)} chunk(s), md5 {md5}")

    if args.backup:
        try:
            st, code, out = run(f"cp -a {args.remote} {args.remote}.bak-$(date +%Y%m%d-%H%M%S) && ls -l {args.remote}.bak-* | tail -1")
            print(out.strip())
        except SystemExit as exc:
            print(f"backup failed: {exc}")

    run(f"rm -f {TMP} && touch {TMP}")
    for index, chunk in enumerate(chunks, 1):
        st, code, out = run(f"cat >> {TMP} <<'B64EOF'\n{chunk}\nB64EOF\nwc -c < {TMP}")
        if st != "Success" or code != 0:
            print(f"chunk {index}/{len(chunks)} failed: {st} {code} {out[:300]}")
            return 1
        print(f"  chunk {index}/{len(chunks)} ok ({out.strip()} B on remote)")

    script = (
        f"base64 -d {TMP} | gunzip > {args.remote}.new && "
        f"chmod {args.mode} {args.remote}.new && "
        f"mv {args.remote}.new {args.remote} && "
        f"rm -f {TMP} && md5sum {args.remote} && ls -l {args.remote}"
    )
    st, code, out = run(script)
    print(out.strip())
    ok = md5 in out
    print(f"[upload {'OK' if ok else 'MISMATCH'} status={st} exit={code}]")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
