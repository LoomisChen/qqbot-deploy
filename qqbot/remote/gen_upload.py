#!/usr/bin/env python3
"""Generate a remote upload script: gzip+base64 blobs -> files on the ECS instance.

Cloud Assistant caps the script size, so every file is gzip-compressed before
being base64'd (roughly 3-4x smaller than raw base64).

  python gen_upload.py <manifest.json> <out.sh>

manifest: [{"local": "...", "remote": "/opt/xx/file", "mode": "644"}, ...]
"""
import base64
import gzip
import json
import sys

manifest = json.load(open(sys.argv[1], encoding="utf-8"))
lines = ["#!/bin/sh", "set -e", "echo UPLOAD_START"]
for item in manifest:
    data = open(item["local"], "rb").read()
    b64 = base64.b64encode(gzip.compress(data, 9)).decode()
    remote = item["remote"]
    mode = item.get("mode", "644")
    lines.append(f'mkdir -p "$(dirname {remote})"')
    lines.append(f"base64 -d <<'B64EOF' | gunzip > {remote}")
    for i in range(0, len(b64), 120):
        lines.append(b64[i:i + 120])
    lines.append("B64EOF")
    lines.append(f"chmod {mode} {remote}")
    lines.append(f'echo "wrote {remote} $(wc -c < {remote}) bytes (gz {len(b64)} b64)"')
lines.append("echo UPLOAD_OK")
open(sys.argv[2], "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
print(f"generated {sys.argv[2]} ({len(''.join(lines))} bytes)")
