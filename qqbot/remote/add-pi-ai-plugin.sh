#!/bin/sh
# Add the pi-ai (OpenAI-compatible) LLM plugin to the headless profile so the
# agent can talk to Alibaba Bailian instead of the DeepSeek official route.
set -e
echo '== pnpm availability =='
docker run --rm dsh-agent:local sh -lc 'which pnpm || (corepack enable >/dev/null 2>&1; which pnpm) || echo NO_PNPM'
echo '== add plugin =='
docker run --rm --network host \
  -v /opt/dsh-agent:/data \
  -e DSH_HOME=/data/home \
  -e NPM_CONFIG_REGISTRY=https://registry.npmmirror.com \
  -e npm_config_registry=https://registry.npmmirror.com \
  dsh-agent:local sh -lc '
    corepack enable >/dev/null 2>&1 || true
    dsh plugin --profile headless add @deepseek-ai/dsh-llm-pi-ai@0.2.2-rc.5 2>&1 | tail -15
  '
echo '== profile package.json =='
cat /opt/dsh-agent/home/profiles/headless/package.json
