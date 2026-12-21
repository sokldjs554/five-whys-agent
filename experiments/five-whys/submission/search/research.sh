#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
unset PRIVATE DEV_ONLY EXTRA DESK_EMBEDDING_URL
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
export BASE="${BASE:-$PWD/../base}" RUNPY="${RUNPY:-$PWD/../runner-env/bin/python}" ENCODERPY="${ENCODERPY:-$PWD/../runner-env/bin/python}"
export PYTHONPATH="$BASE/runner/vendor/fivewhys-agent/src" QWEN_HOME="${QWEN_HOME:-$BASE/runner/runtime}"
export TARGET="$PWD/replay/search" DESK_ENCODER_DIR="${DESK_ENCODER_DIR:-$PWD/replay/model}"
mkdir -p "$TARGET/main" "$TARGET/extra"
taskset -c 3 "$ENCODERPY" search/startup.py >"$TARGET/startup.jsonl"
taskset -c 3 "$ENCODERPY" -m uvicorn fivewhys.desk.embedding_service:app --host 127.0.0.1 --port 19842 >"$TARGET/encoder.log" 2>&1 &
enc=$!
trap 'kill "$enc" || true' EXIT
until curl -fsS http://127.0.0.1:19842/openapi.json >/dev/null 2>&1;do kill -0 "$enc";sleep 1;done
taskset -c 3 "$RUNPY" search/profile.py >"$TARGET/profile.jsonl"
taskset -c 3 "$RUNPY" search/run.py 4 "$TARGET/main/4.jsonl"
kill "$enc";wait "$enc" || true;trap - EXIT
for n in 0 2 1 3 5;do taskset -c 4 "$RUNPY" search/run.py "$n" "$TARGET/main/$n.jsonl";done
for n in 5 0 3;do EXTRA=1 taskset -c 3 "$RUNPY" search/run.py "$n" "$TARGET/extra/$n.jsonl";done
bash search/calibrate.sh
"$RUNPY" search/report.py "$TARGET" replay/tables
