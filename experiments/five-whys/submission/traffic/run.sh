#!/usr/bin/env bash
# Start from experiments/five-whys/submission after preparing the pinned V16 lab.
set -eu
cd "$(dirname "$0")"
export BASE="${BASE:-$PWD/../../base}" RUNPY="${RUNPY:-$PWD/../../runner-env/bin/python}" QWEN_HOME="${QWEN_HOME:-$BASE/runner/runtime}"
export DRIVER="${DRIVER:-$PWD/../../tools/bin/python}" PYTHONDONTWRITEBYTECODE=1
unset DESK_EMBEDDING_URL PRIVATE DEV_ONLY EXTRA CAP LEASE
one() {
 PROFILE="$1" PORT="$4" taskset -c "$5" "$DRIVER" load.py "$2" "$3" "../replay/traffic/$1-$2-$3"
}
case "$1" in
 trial) one edge C trial 19910 0-1 ;;
 soak) one edge C soak 19912 4 ;;
 rates) one edge C rates 19934 3 ;;
 compare)
  for pair in 'base C' 'k8 E' 'edge C' 'base E' 'k8 C' 'edge E';do one $pair compare 19914 0-2;done ;;
 policy)
  for p in C E;do
    one edge "$p" policy 19914 0-2
    CAP=18 one edge "$p" bounded 19914 0-2
  done ;;
 paced)
  for p in base edge;do one "$p" C paced 19957 1-2;done ;;
 *) echo 'trial | soak | rates | compare | policy | paced';exit 2 ;;
esac
