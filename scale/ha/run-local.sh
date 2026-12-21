set -eu
cd "$(dirname "$0")"/..
: "${RUNS:?new isolated path}" "${REDIS_BINARY:?local Redis}" "${PY:?python executable}"
export LAB_PORT=20300 PYTHONDONTWRITEBYTECODE=1
mkdir -p "$RUNS"
for mode in infra model constant;do
 for engine in single ha;do
  taskset -c "${CORES:-0-2}" "$PY" ha/compare.py "$RUNS/$engine-$mode" "$mode" "$engine"
 done
done
