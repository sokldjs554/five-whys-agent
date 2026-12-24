#!/bin/bash
# Disposable Redis socket for desk tests. Recovery tests use separate loopback servers. Run from repository root.
set -euo pipefail
export PYTHONPATH="$PWD/src"
unset DESK_REDIS_URL DESK_TEST_REDIS_URL PRACTICE_REDIS_SOCKET REDIS_URL
node --version
npm --prefix scale/ha ls --depth=0 ioredis redis
scratch=$(mktemp -d /tmp/fw-review.XXXXXXXX)
export PRACTICE_REDIS_SOCKET="$scratch/redis.sock"
export DESK_TEST_REDIS_URL="unix://$PRACTICE_REDIS_SOCKET"
redis-server --dir "$scratch" --port 0 --unixsocket "$PRACTICE_REDIS_SOCKET" --unixsocketperm 700 --save "" --appendonly no > "$scratch/redis.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
for n in {1..80}; do
  if test -S "$PRACTICE_REDIS_SOCKET"; then break; fi
  sleep 0.1
done
test -S "$PRACTICE_REDIS_SOCKET" || { cat "$scratch/redis.log"; exit 1; }
report="${FIVEWHYS_JUNIT:-$scratch/pytest.xml}"
python -m pytest -o addopts='' -q -rs --junitxml="$report" tests review
python - "$report" <<'CHECK'
from collections import Counter
from xml.etree.ElementTree import parse
import sys

cases = parse(sys.argv[1]).findall(".//testcase")
counts = Counter(case.get("classname", "") for case in cases)
minimum = {"tests.test_zerogpu_replay": 12, "tests.test_v25_grounding": 9, "tests.test_redis_recovery": 61, "tests.test_evaluation": 51, "tests.test_index_contracts": 8, "tests.test_mcp_tools": 110}
missing = [name for name, number in minimum.items() if counts[name] < number]
bad = [case.get("name") for case in cases
       if any(case.find(tag) is not None for tag in ("skipped", "error", "failure"))]
print(f"Total {len(cases)}, Redis recovery {counts['tests.test_redis_recovery']}, "
      f"evaluation {counts['tests.test_evaluation']}, skipped or failed {len(bad)}")
if len(cases) < 629 or missing or bad:
    raise SystemExit(f"Incomplete regression suite. Missing groups {missing}, affected tests {bad[:10]}")
print(sys.argv[1])
CHECK
