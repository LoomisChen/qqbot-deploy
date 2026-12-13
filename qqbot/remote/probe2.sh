#!/bin/sh
echo "=== docker ps -a ==="
docker ps -a --format '{{.Names}} | {{.Image}} | {{.Status}} | {{.Ports}}'
echo
echo "=== /opt/qqbot-bot tree ==="
find /opt/qqbot-bot -maxdepth 2 -printf '%y %10s %p\n' 2>/dev/null | sort -k3
echo
echo "=== waylay image metadata ==="
docker image inspect micuks/waylay:0.4.3 --format 'CMD={{json .Config.Cmd}} ENTRY={{json .Config.Entrypoint}} EXPOSED={{json .Config.ExposedPorts}} WORKDIR={{.Config.WorkingDir}} USER={{.Config.User}}'
echo
echo "=== waylay env ==="
docker image inspect micuks/waylay:0.4.3 --format '{{range .Config.Env}}{{println .}}{{end}}'
echo
echo "=== ports listening ==="
ss -lntp 2>/dev/null | grep -E ':(3001|13000|8080|6185|6099)\b' || echo "(none of those ports)"
echo
echo "=== qwen-agent container ==="
docker inspect qwen-agent --format '{{.State.Status}} restarts={{.RestartCount}}' 2>/dev/null || echo "(no qwen-agent)"
