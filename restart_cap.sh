#!/bin/bash
# SH20Cap: separate process on 127.0.0.1:5200, reached only through SH20 /cap
cd /home/kot/sh20cap
export SH20_CAP_DATA=/home/kot/sh20cap_data SH20_DIR=/home/kot/sh20
mkdir -p "$SH20_CAP_DATA" && chmod 700 "$SH20_CAP_DATA"
pkill -f "python -m cap\.app_cap$" 2>/dev/null
sleep 1
nohup /home/kot/sh20/.venv/bin/python -m cap.app_cap >> cap.log 2>&1 < /dev/null &
disown
sleep 1
tail -n 20 cap.log
