#!/bin/bash
# Disposable Redis, local Unix socket only. Run from repository root.
set -euo pipefail
export PYTHONPATH="$PWD/src"
unset DESK_REDIS_URL DESK_TEST_REDIS_URL PRACTICE_REDIS_SOCKET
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
python -m pytest -o addopts='' -q -rs --junitxml="$scratch/pytest.xml" tests review
python - "$scratch/pytest.xml" <<'PY'
from xml.etree.ElementTree import parse
import sys
suite = parse(sys.argv[1]).find('testsuite')
assert int(suite.get('tests')) >= 209 and not int(suite.get('skipped')), suite.attrib
print(sys.argv[1])
PY
