#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
: "${REDIS_BINARY:?local redis-server}" "${BASE:?V18 base directory}" "${QWEN_HOME:?runtime}" "${PY:?path to python}"
out=${RUNS:-$PWD/runs}
mkdir -p "$out"
cd "$out"
out=$PWD
cd - >/dev/null
run(){ local name=$1;shift;taskset -c "${CORES:-0-2}" "$PY" bench.py "$out/$name" "$@"; }
case "$1" in
 smoke) run smoke test v18-2-2-1-1 stream-2-2-1-1;;
 infra) run infra infra v18-2-0-1-1 stream-2-0-1-1 stream-4-0-1-1 stream-8-0-1-1 stream-1-0-1-1;;
 control) run control infra same-2-0-1-1;;
 matrix)
   items=()
   for w in 1 2 4 8;do for s in 1 2 4 8;do items+=("stream-$w-$s-1-1");done;done
   run matrix matrix "${items[@]}" stream-2-2-1-0 stream-4-4-1-0 stream-2-2-2-1 stream-4-4-2-1;;
 model) run model model v18-2-2-1-1 same-2-2-1-1 stream-2-2-1-1 stream-2-2-2-1;;
 mix) run mix mix v18-2-2-1-1 stream-2-2-1-1 stream-2-2-2-1;;
 finalist) run finalist model stream-4-8-1-1;;
 quota) run quota quota v18-2-2-1-1;;
 rates) run rates rates stream-2-2-2-1;;
 steady) run steady steady stream-2-2-2-1;;
 soak) export LAB_PORT=19500 CORES=3,4;run soak soak stream-2-2-2-1;;
 *) exit 2;;
esac
