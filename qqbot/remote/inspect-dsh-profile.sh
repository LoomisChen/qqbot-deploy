#!/bin/sh
P=/opt/dsh-agent/home/profiles/headless
echo '== dir =='
ls -la "$P" 2>&1 | head -20
echo '== package.json =='
cat "$P/package.json" 2>/dev/null
echo '== cordis.yml =='
head -30 "$P/cordis.yml" 2>/dev/null
echo '== cordis.patch.yml =='
head -30 "$P/cordis.patch.yml" 2>/dev/null
echo '== plugins =='
ls "$P/node_modules/@deepseek-ai" 2>/dev/null | head -40
echo '== plugin count =='
ls "$P/node_modules/@deepseek-ai" 2>/dev/null | wc -l
echo '== pi-ai present? =='
ls -d "$P/node_modules/@deepseek-ai/dsh-llm-pi-ai" 2>&1
echo '== home =='
ls -la /opt/dsh-agent/home | head -12
