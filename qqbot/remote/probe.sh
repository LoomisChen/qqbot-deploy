#!/bin/sh
echo RC_OK
hostname
date
echo "--- images ---"
docker images --format '{{.Repository}}:{{.Tag}} {{.Size}}'
echo "--- waylay pull log (tail) ---"
tail -n 12 /var/log/waylay-keep.log 2>/dev/null || echo "(no log)"
echo "--- mem ---"
free -m
echo "--- disk ---"
df -h / | tail -1
echo "--- procs ---"
ps -eo pid,etimes,stat,rss,comm --sort=-rss | head -6
