#!/bin/sh
A=/tmp/AstrBot-master
echo DASHBOARD
ls -la $A/dashboard 2>/dev/null | head -12
echo DASHBOARD_BUILD_ARTIFACT
find $A/dashboard -maxdepth 2 -name 'index.html' -o -maxdepth 2 -name 'dist' -type d 2>/dev/null | head -5
echo PYPROJECT_HEAD
head -30 $A/pyproject.toml 2>/dev/null
echo DEBIAN_APT
curl -s -o /dev/null -m 15 -w 'deb.debian.org=%{http_code}\n' https://deb.debian.org/debian/dists/bookworm/Release
curl -s -o /dev/null -m 15 -w 'aliyun_debian=%{http_code}\n' https://mirrors.aliyun.com/debian/dists/bookworm/Release
echo PYPI
curl -s -o /dev/null -m 15 -w 'aliyun_pypi=%{http_code}\n' https://mirrors.aliyun.com/pypi/simple/
