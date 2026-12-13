#!/bin/sh
echo NCLATEST_CDN
curl -sL -m 25 -o /tmp/napcat.sh -w 'code=%{http_code} size=%{size_download}\n' https://nclatest.znin.net/NapNeko/NapCat-Installer/main/script/install.sh
head -5 /tmp/napcat.sh 2>/dev/null

echo RELEASES_HTML
curl -sL -m 25 https://github.com/NapNeko/NapCatQQ/releases -o /tmp/rel.html
grep -o 'releases/tag/[^"]*' /tmp/rel.html | head -5

echo LAGRANGE_RELEASES
curl -sL -m 25 https://github.com/LagrangeDev/Lagrange.OneBot/releases -o /tmp/rel2.html
grep -o 'releases/tag/[^"]*' /tmp/rel2.html | head -5
