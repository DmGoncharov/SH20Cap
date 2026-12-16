#!/bin/bash
# SH20Cap at the root of its own address (xixbuild.legionofdeath.ru:9000), own EVE application from sso.env
cd /home/kot/sh20cap
SSO=/home/kot/sh20cap_data/sso.env
[ -r "$SSO" ] || { echo "no $SSO: the EVE application keys are not set yet"; exit 1; }
set -a; . "$SSO"; set +a
export SH20_CAP_DATA=/home/kot/sh20cap_data SH20_DIR=/home/kot/sh20 SH20_CAP_PREFIX= SH20_CAP_HOST=0.0.0.0 SH20_CAP_PORT=9000
pkill -f "python -m cap\.app_cap root$" 2>/dev/null
pkill -f "http\.server 9000" 2>/dev/null
sleep 1
nohup /home/kot/sh20/.venv/bin/python -m cap.app_cap root >> cap_root.log 2>&1 < /dev/null &
disown
sleep 1
tail -n 20 cap_root.log
