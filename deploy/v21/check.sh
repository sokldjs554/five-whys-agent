#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONPATH="$PWD/deploy/v21:$PWD/src" OPENBLAS_NUM_THREADS=1 QWEN_SIZE=0.5
export QWEN_HOME="${QWEN_HOME:-$PWD/runtime}"
python deploy/v21/manifest.py
unset FIVEWHYS_WORKER_KEY
command -v redis-server >/dev/null || { echo "Install redis-server 7 or later" >&2; exit 1; }
dir=$(mktemp -d /tmp/fw21.XXXXXXXX)
redis-server --dir "$dir" --port 0 --unixsocket "$dir/r.sock" --unixsocketperm 700 --save "" --appendonly no > "$dir/log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
export STREAM_URL="unix://$dir/r.sock"
python deploy/v21/verify.py
