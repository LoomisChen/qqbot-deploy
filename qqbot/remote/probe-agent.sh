#!/bin/sh
echo '== cpu/mem =='
nproc
free -m
echo '== disk =='
df -h / /opt 2>/dev/null | tail -3
echo '== swap =='
swapon --show
echo '== runtimes =='
node -v 2>&1
npm -v 2>&1
python3 -V
docker --version
echo '== egress =='
for u in https://registry.npmjs.org https://pypi.org/simple/ https://dashscope.aliyuncs.com; do
  printf '%s -> ' "$u"
  curl -s -o /dev/null -w '%{http_code} %{time_total}s\n' --max-time 8 "$u"
done
echo '== images =='
docker images --format '{{.Repository}}:{{.Tag}} {{.Size}}'
echo '== containers =='
docker ps -a --format '{{.Names}} {{.Status}} {{.Image}}'
echo '== os =='
head -3 /etc/os-release
echo '== mem detail =='
docker stats --no-stream --format '{{.Name}} {{.MemUsage}} {{.CPUPerc}}'
