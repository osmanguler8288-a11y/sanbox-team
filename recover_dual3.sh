#!/usr/bin/env bash
# One-shot recovery after both CUDA processes have already exited. No reset or kill.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
d=../v3
exec 9>"$d/recover.lock"
flock -n 9
healthy() { curl --max-time 4 -fsS "http://127.0.0.1:$1/health" 2>/dev/null | grep -q '"ok"'; }
while [[ ! -e "$d/PAUSE" && ! -e "$d/complete.json" ]]; do
    if flock -n "$d/lock" true && flock -n "$d/queue.lock" true && healthy 18438 &&
       nvidia-smi --query-gpu=index,memory.free,utilization.gpu --format=csv,noheader,nounits 2>/dev/null |
       awk -F, '$1~/^[01]$/ && $2+0>25000 && $3+0<10 {n++} END {exit n!=2}'; then
        for g in 0 1; do
            pid=$(cat "$d/gpu$g.pid")
            if kill -0 "$pid" 2>/dev/null || healthy "$((18439-2*g))"; then exit 2; fi
        done
        stamp=$(date +%s)
        for g in 0 1; do
            QWEN_GPU=$g QWEN_PORT=$((18439-2*g)) nohup bash ../v2/start-sample.sh 9>&- > "$d/gpu$g-$stamp.log" 2>&1 </dev/null &
            echo $! > "$d/gpu$g.pid"
        done
        for i in {1..60}; do
            if healthy 18437 && healthy 18439 && healthy 18438; then
                [[ ! -e "$d/PAUSE" && ! -e "$d/complete.json" ]] || exit 3
                echo $$ > "$d/queue.pid"
                exec bash run3.sh >> "$d/campaign.log" 2>&1
            fi
            sleep 5
        done
        exit 4
    fi
    sleep 120
done
