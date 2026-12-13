#!/bin/sh
echo GHPROXY_RAW_INSTALLER
curl -sL -m 30 -o /tmp/install.sh -w 'code=%{http_code} size=%{size_download}\n' \
  https://gh-proxy.com/https://raw.githubusercontent.com/NapNeko/NapCat-Installer/main/script/install.sh
head -3 /tmp/install.sh 2>/dev/null

echo TENCENT_DLDIR
curl -s -o /dev/null -m 15 -w 'dldir1=%{http_code}\n' https://dldir1.qq.com/

echo QQ_OFFICIAL_API
curl -s -o /dev/null -m 15 -w 'sgroup=%{http_code}\n' https://api.sgroup.qq.com/

echo GHPROXY_NAP CAT_README
curl -sL -m 30 -o /tmp/nc_readme.md -w 'code=%{http_code} size=%{size_download}\n' \
  https://gh-proxy.com/https://raw.githubusercontent.com/NapNeko/NapCatQQ/main/README.md
head -5 /tmp/nc_readme.md 2>/dev/null
