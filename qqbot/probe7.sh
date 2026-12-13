#!/bin/sh
A=/tmp/AstrBot-master
echo DASHBOARD_DIR_FULL
ls -a $A/dashboard
echo GREP_DASHBOARD_PATH
grep -rn "dashboard" $A/main.py $A/astrbot/core/*.py 2>/dev/null | head -12
echo GREP_DIST
grep -rn "dist" $A/astrbot/core/astrbot_config.py $A/astrbot/core/*.py 2>/dev/null | grep -i dashboard | head -8
echo NPMMIRROR
curl -s -o /dev/null -m 15 -w 'npmmirror=%{http_code}\n' https://registry.npmmirror.com/
