#!/bin/sh
# Point the headless profile at Alibaba Bailian and run one real task.
set -e
P=/opt/dsh-agent/home/profiles/headless
mkdir -p /opt/dsh-agent/work

cat > "$P/cordis.patch.yml" <<'YAML'
# Bailian (OpenAI-compatible) as the only model route for the cloud agent.
- id: llm-pi-ai
  name: "@deepseek-ai/dsh-llm-pi-ai"
  config:
    providers:
      bailian:
        displayName: 阿里云百炼
        apiKeyEnv: BAILIAN_API_KEY
        api: openai-completions
        baseURL: https://dashscope.aliyuncs.com/compatible-mode/v1
        defaultContextWindow: 1000000
        defaultMaxTokens: 32768
        reasoning: max
        compat:
          thinkingFormat: qwen
          supportsDeveloperRole: false
          supportsStore: false
          maxTokensField: max_tokens
        models:
          - id: qwen3.8-flash
            name: 千问3.8 Flash
            contextWindow: 1000000
            reasoningEfforts:
              off:
              low: low
              medium: medium
              high: high
              max: max
          - id: qwen4-max
            name: 千问4 Max
            contextWindow: 1000000
            reasoningEfforts:
              off:
              low: low
              medium: medium
              high: high
              max: max
- id: agent-default-model
  name: "@deepseek-ai/dsh-agent-default-model"
  config:
    provider: bailian
    model: qwen3.8-flash
    reasoningEffort: max
YAML

KEY=$(grep '^API_KEY=' /opt/qqbot-bot/.env.group | cut -d= -f2-)
echo "key length: ${#KEY}"

echo '== headless run =='
timeout 180 docker run --rm --network host \
  -v /opt/dsh-agent:/data \
  -w /data/work \
  -e DSH_HOME=/data/home \
  -e BAILIAN_API_KEY="$KEY" \
  dsh-agent:local dsh headless '回答：1+1 等于几？只回数字' 2>&1 | tail -25
echo "EXIT=$?"
