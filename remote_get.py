#!/usr/bin/env python3
"""Download one file from the ECS (base64 over Cloud Assistant).

  python remote_get.py <remote-path> <local-path>
"""

import base64
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def main() -> int:
    remote, local = sys.argv[1], sys.argv[2]
    proc = subprocess.run(
        [PY, os.path.join(HERE, "rc.py"), "--cmd", f"base64 -w0 {remote}"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    out = proc.stdout
    lines = [ln.strip() for ln in out.splitlines()
             if ln.strip() and not ln.startswith("[invoke") and "status=" not in ln]
    blob = "".join(lines)
    if not blob:
        print(f"no data (exit {proc.returncode}): {out[-400:]} {proc.stderr[-400:]}")
        return 1
    data = base64.b64decode(blob)
    os.makedirs(os.path.dirname(os.path.abspath(local)), exist_ok=True)
    with open(local, "wb") as fh:
        fh.write(data)
    print(f"{remote} -> {local} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
