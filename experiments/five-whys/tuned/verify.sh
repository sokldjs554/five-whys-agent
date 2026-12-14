#!/bin/bash
set -eu
run(){ PORT=19700 taskset -c 0-3 ../tools/bin/python load.py "$1" "$2" "../runs/$3"; }
run C fault recovery
for limit in 6 12 20; do CAP=$limit run C cap cap$limit; done
run C control polling
REDIS_BINARY="$(realpath ../tools/lib/python3.12/site-packages/redislite/bin/redis-server)" run C control redis
for i in 1 2 3; do
  NO_PREFIX=1 run C cold cold$i
  run C cold prefix$i
done
for p in A B C D E; do run "$p" paced "paced$p"; done
run C window window
