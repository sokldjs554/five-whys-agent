set -eu
cd "$(dirname "$0")"
export PORT=19830 BASE="${BASE:-$PWD/../../base}" QWEN_HOME="${QWEN_HOME:-$PWD/../../base/runner/runtime}" RUNPY="${RUNPY:-$PWD/../../runner-env/bin/python}"
for p in F G H I;do
 for mode in matrix paced; do
  tag=$p; if [ "$mode" = paced ];then tag=paced$p;fi
  taskset -c 0-3 "${DRIVER:-../../tools/bin/python}" load.py "$p" "$mode" "../runs/$tag"
 done
done
