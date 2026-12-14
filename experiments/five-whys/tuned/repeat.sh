#!/bin/bash
# Retest two more outages with the unmodified V16 240s reclaim interval.
set -eu
cd "$(dirname "$0")"
export RUNPY="${RUNPY:-$PWD/../runner-env/bin/python}" QWEN_HOME="${QWEN_HOME:-$PWD/../base/runner/runtime}" BASE="${BASE:-$PWD/../base}"
export PORT=19760
tmp=$(mktemp -d "$PWD/../wide-XXXXXXXX")
cp engine.py queue.mjs load.py config.json "$tmp/"
cd "$tmp"
python3 - <<'PY'
from pathlib import Path
p=Path('load.py')
s=p.read_text()
assert ' audit=ctl("rows")' in s
p.write_text(s.replace(' audit=ctl("rows")',''' audit=ctl("rows")
 if inject=='lose':
  for _ in range(100):
   if audit['reack']:break
   gevent.sleep(.1)
   audit=ctl('rows')'''))
PY
for i in 2 3;do taskset -c 0-3 ../tools/bin/python load.py C fault "../runs/recovery$i";done
