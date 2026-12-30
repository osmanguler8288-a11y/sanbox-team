#!/usr/bin/env bash
# CPU-only wait. V3 owns its own services and locks. B4 launches separate PIDs.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
source ../.venv/bin/activate
export PYTHONPATH="$(realpath ../v2/env/extra)" OPENBLAS_NUM_THREADS=1
b=../budget4
v=../v3
mkdir -p "$b"
exec 8>"$b/queue.lock"
flock -n 8
healthy() { curl --max-time 4 -fsS "http://127.0.0.1:$1/health" 2>/dev/null | grep -q '"ok"'; }
ready() {
    [[ -s "$v/complete.json" && ! -e "$v/PAUSE" && ! -e "$b/PAUSE" && ! -e "$b/complete.json" ]] &&
    flock -n "$v/queue.lock" true && flock -n "$v/lock" true &&
    healthy 18438 && ! healthy 18437 && ! healthy 18439 && python idle4.py
}
echo "Waiting for verified V3 completion, free GPUs and CUDA."
while [[ ! -e "$b/PAUSE" && ! -e "$b/complete.json" ]]; do
    if ready; then
        sleep 10
        ready || continue
        exec 7>"$v/queue.lock"
        flock -n 7 || exit 3
        exec 6>"$v/lock"
        flock -n 6 || exit 3
        services=()
        cleanup() {
            for pid in "${services[@]}"; do
                if [[ $(ps -p "$pid" -o ppid= | tr -d ' ') == "$$" ]]; then
                    kill -TERM "$pid" 2>/dev/null || true
                fi
            done
        }
        trap cleanup EXIT
        tag=$(date +%s)
        for g in 0 1; do
            QWEN_GPU=$g QWEN_PORT=$((18439-2*g)) bash ../v2/start-sample.sh 6>&- 7>&- 8>&- > "$b/gpu$g-$tag.log" 2>&1 </dev/null &
            services+=("$!")
        done
        for i in {1..60}; do
            if healthy 18437 && healthy 18439 && healthy 18438; then
                python -u campaign4.py run
                exit 0
            fi
            sleep 5
        done
        exit 4
    fi
    sleep 120
done
