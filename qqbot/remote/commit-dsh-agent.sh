#!/bin/sh
set -e
echo '== probe CLI surface =='
docker commit dsh-agent-build dsh-agent:local >/dev/null
docker rm -f dsh-agent-build >/dev/null 2>&1 || true
docker images dsh-agent:local --format '{{.Repository}}:{{.Tag}} {{.Size}}'
echo '== dsh --help =='
docker run --rm dsh-agent:local dsh --help 2>&1 | head -60
echo '== dsh --version =='
docker run --rm dsh-agent:local dsh --version 2>&1 | head -3
