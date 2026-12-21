#!/usr/bin/env bash
set -euo pipefail
mode=$1
data=${2:-cases}
unset FIVEWHYS_WORKER_KEY STREAM_URL
export PYTHONPATH="$PWD/engine/deploy/v21:$PWD/engine/src" QWEN_SIZE=0.5 OPENBLAS_NUM_THREADS=1 RENDER_GIT_COMMIT=11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb
: "${QWEN_HOME:?Set QWEN_HOME to the local Qwen directory}"
node evaluate.mjs "$mode" plan "$data"
for rep in 1 2 3;do
 ds=$(mktemp -d /tmp/fw25.XXXXXXXX)
 redis-server --port 0 --unixsocket "$ds/r.sock" --unixsocketperm 700 --dir "$ds" --save "" --appendonly no > "$ds/log" 2>&1 &
 pid=$!
 trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
 for tick in {1..100}; do test -S "$ds/r.sock" && break; sleep .05; done
 STREAM_URL="unix://$ds/r.sock" python -u verify.py "$data-$mode"
 kill "$pid" && wait "$pid"
 trap - EXIT
 node evaluate.mjs "$mode" score "$data"
 cp "$data-$mode.scores.json" "$data-$mode-$rep.json"
 cp "$data-$mode.raw" "$data-$mode-$rep.raw"
done
