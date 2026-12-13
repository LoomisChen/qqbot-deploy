import base64, pathlib, sys
txt = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
b64 = txt.split("QR_B64_BEGIN")[1].split("QR_B64_END")[0].strip()
out = pathlib.Path(sys.argv[2]); out.parent.mkdir(parents=True, exist_ok=True)
data = base64.b64decode(b64)
out.write_bytes(data)
print("bytes", len(data), "magic", data[:8].hex(), "->", out)
