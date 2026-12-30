#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
source ../.venv/bin/activate
export PYTHONPATH="$(realpath ../v2/env/extra)" OPENBLAS_NUM_THREADS=1
exec 8>../v3/queue.lock
flock -n 8
if [[ -n "${1:-}" ]]; then
    while kill -0 "$1" 2>/dev/null && [[ ! -s ../v3/calibration.json ]]; do
        [[ ! -e ../v3/PAUSE ]] || exit 3
        sleep 15
    done
    sleep 2
fi
[[ -s ../v3/calibration.json && -s ../v3/preflight.json && ! -e ../v3/PAUSE ]]
python - <<'PY'
from campaign3 import *
counts=read(D/'preflight.json')
assert len(counts)==len(read(D/'tasks.json'))+len(read(D/'extra.json')) and max(counts)<=10500
rows={r['index']:r for r in read(D/'tasks.json')}
for t in PILOT:
    for config in [0,3]:
        for cap in [4000,6000]:
            for rounds in [1,2]:
                for seed in SEEDS:
                    job=(rows[t],fixed()[config],cap,rounds,seed,'pilot')
                    check(job,read(D/f'v3.0-pilot-{cap}-r{rounds}'/'train'/str(t)/f'{config}-{seed}'/'metrics.json'))
print('72 verified, selected',choose(read(D/'calibration.json')))
PY
python -u campaign3.py
python audit3.py
# Only release the two executor services launched by this campaign.
for g in 0 1; do
    pid=$(cat "../v3/gpu$g.pid")
    if [[ $(ps -p "$pid" -o args=) == *"llama-server"*Qwen3.8-27B*"--port $((18439-2*g)) "* ]]; then
        kill -TERM "$pid"
    fi
done
