#!/bin/sh
A=/tmp/AstrBot-master
echo DOCKERFILE_REST
sed -n '40,140p' $A/Dockerfile
echo DASHBOARD_BUILD_DEF
grep -E '"(build|dev|preview)"' $A/dashboard/package.json
echo VITE_OUTDIR
grep -rn 'outDir' $A/dashboard/vite.config.* 2>/dev/null | head -5
echo COMPOSE
cat $A/compose.yml 2>/dev/null | head -40
