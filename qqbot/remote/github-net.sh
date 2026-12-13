#!/bin/sh
echo "=== DNS ==="
for h in github.com api.github.com codeload.github.com raw.githubusercontent.com objects.githubusercontent.com ssh.github.com; do
  printf '%-32s ' "$h"
  getent hosts "$h" | head -1 | awk '{print $1}'
done

echo
echo "=== HTTPS 状态码 / 建连耗时 ==="
for u in https://github.com https://api.github.com \
         https://codeload.github.com https://raw.githubusercontent.com \
         https://objects.githubusercontent.com https://gist.github.com; do
  printf '%-42s ' "$u"
  curl -s -o /dev/null --max-time 12 -w 'http=%{http_code} dns=%{time_namelookup}s conn=%{time_connect}s total=%{time_total}s\n' "$u" || echo "(curl 失败)"
done

echo
echo "=== git 智能 HTTP 端点（能否 clone）==="
printf 'info/refs upload-pack: '
curl -s -o /dev/null --max-time 15 -w 'http=%{http_code}\n' \
  'https://github.com/octocat/Hello-World.git/info/refs?service=git-upload-pack' || echo "(失败)"

echo
echo "=== 下载速度抽样（codeload 小仓 tar.gz）==="
curl -sL --max-time 60 -o /tmp/gh-speed.bin \
  -w 'http=%{http_code} size=%{size_download}B speed=%{speed_download}B/s time=%{time_total}s\n' \
  'https://codeload.github.com/octocat/Hello-World/tar.gz/refs/heads/master' || echo "(下载失败)"
ls -l /tmp/gh-speed.bin 2>/dev/null; rm -f /tmp/gh-speed.bin

echo
echo "=== SSH 22 / 443 ==="
for target in "github.com 22" "ssh.github.com 443"; do
  set -- $target
  printf '%-20s ' "$1:$2"
  timeout 12 ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -o ConnectTimeout=8 -T -p "$2" git@"$1" 2>&1 | head -1
done

echo
echo "=== 服务端是否装了 git ==="
command -v git && git --version || echo "(未安装 git)"
