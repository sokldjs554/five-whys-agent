#!/usr/bin/env bash
set -eu
# Run from the submission directory, after installing model and Python dependencies.
export OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false OPENBLAS_NUM_THREADS=1
cpu=${CALIBRATION_CPU:-0}
mkdir -p "$TARGET/paired" "$TARGET/economy" "$TARGET/logs"
start(){
 taskset -c "$cpu" "$ENCODERPY" -m uvicorn "$1":app --app-dir search --host 127.0.0.1 --port 19842 >"$TARGET/logs/$1.log" 2>&1 &
 enc=$!
 trap 'kill "$enc" || true' EXIT
 until curl -fsS http://127.0.0.1:19842/openapi.json >/dev/null 2>&1;do kill -0 "$enc"; sleep 1;done
}
stop(){
 kill "$enc"
 wait "$enc" || true
 trap - EXIT
}
run(){
 date -u
 taskset -c "$cpu" "$RUNPY" search/run.py "$2" "$TARGET/$1/$2.jsonl" >"$TARGET/logs/$1-$2.log" 2>&1
}
start fivewhys.desk.embedding_service
run paired 4
stop
start encoder
taskset -c "$cpu" "$RUNPY" search/profile.py >"$TARGET/profile-economy.jsonl"
run economy 4
stop
for i in 3 5 0;do run paired "$i";done
date -u
