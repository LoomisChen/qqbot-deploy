#!/bin/sh
docker exec dsh-agent-build sh -lc '
  curl -s -o /dev/null -w "npmmirror-registry %{http_code} %{time_total}s\n" --max-time 10 https://registry.npmmirror.com/@deepseek-ai%2fdsh
  curl -s -o /dev/null -w "npmjs-tarball %{http_code} %{time_total}s\n" --max-time 20 https://registry.npmjs.org/@deepseek-ai/dsh/-/dsh-0.2.2-rc.5.tgz
  curl -s -o /dev/null -w "npmmirror-tarball %{http_code} %{time_total}s\n" --max-time 20 https://registry.npmmirror.com/@deepseek-ai/dsh/-/dsh-0.2.2-rc.5.tgz
'
