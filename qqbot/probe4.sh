#!/bin/sh
A=/tmp/AstrBot-master
echo PLATFORM_SOURCES
ls $A/astrbot/core/platform/sources/ 2>/dev/null
echo GREP_QQ_OFFICIAL
grep -ril 'qq_official\|botpy\|QQOfficial' $A/astrbot 2>/dev/null | head -8
echo REQUIREMENTS
ls $A | head -20
grep -i 'botpy' $A/pyproject.toml 2>/dev/null | head -5
