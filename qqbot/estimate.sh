#!/bin/sh
# Measure pull throughput and estimate remaining time.

R1=$(cat /sys/class/net/eth0/statistics/rx_bytes)
sleep 20
R2=$(cat /sys/class/net/eth0/statistics/rx_bytes)
RATE=$(( (R2 - R1) / 20 ))
echo "RATE_BYTES_PER_SEC=$RATE"
echo "RATE_MB_PER_SEC=$(( RATE / 1048576 ))"

echo "--- pull progress ---"
grep -c 'Pull complete' /var/log/waylay-keep.log 2>/dev/null || echo 0
tail -2 /var/log/waylay-keep.log 2>/dev/null

echo "--- manifest ---"
docker manifest inspect docker.1ms.run/micuks/waylay:0.4.3 > /tmp/waylay-manifest.json 2>/tmp/waylay-manifest.err
echo "exit=$?"
head -c 200 /tmp/waylay-manifest.err

python3 - <<'PY'
import json, os, re, glob

total = 0
try:
    with open('/tmp/waylay-manifest.json') as f:
        m = json.load(f)
    layers = m.get('layers', [])
    total = sum(l.get('size', 0) for l in layers)
    print('manifest_layers=%d total_bytes=%d total_mb=%.1f' % (len(layers), total, total / 1048576))
except Exception as e:
    print('manifest_parse_failed:', e)

# how much has docker already unpacked for this image tag
for cid_file in glob.glob('/var/lib/docker/image/overlay2/imagedb/content/sha256/*'):
    pass

du = 0
try:
    import subprocess
    out = subprocess.check_output(['du', '-sb', '/var/lib/docker/overlay2'], timeout=120).decode()
    du = int(out.split()[0])
    print('overlay2_bytes=%d (%.1f GB)' % (du, du / 1073741824))
except Exception as e:
    print('du_failed:', e)
PY
