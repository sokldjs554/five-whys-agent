#!/bin/bash
# Keep the actual DB, quota, workers, model and session population across both phases.
set -eu
cd "$(dirname "$0")"
export RUNPY="${RUNPY:-$PWD/../runner-env/bin/python}" QWEN_HOME="${QWEN_HOME:-$PWD/../base/runner/runtime}" BASE="${BASE:-$PWD/../base}"
export PORT=19770
tmp=$(mktemp -d "$PWD/../wide-XXXXXXXX")
cp engine.py queue.mjs load.py config.json "$tmp/"
cd "$tmp"
python3 - <<'PY'
from pathlib import Path
p=Path("load.py")
s=p.read_text()
assert s.count(" rows=[t.value for t in tasks]")==1
s=s.replace(" rows=[t.value for t in tasks]", """ if inject=='drain':
  # The initial requests have all returned. Preserve the database and clock.
  before=ctl("rows")
  assert len(before['jobs'])==12
  assert all(j['status']=='answered' for j in before['jobs'])
  follow=[gevent.spawn(one,i,kind,tag,time.perf_counter(),seed+1) for i in range(5)]
  gevent.joinall(follow,raise_error=True)
  tasks.extend(follow)
 rows=[t.value for t in tasks]""")
s=s.replace(" elif mode=='cold':",""" elif mode=='drain':
  for i in range(3):run('drain-'+str(i),100,seed=i,inject='drain')
 elif mode=='cold':""")
p.write_text(s)
PY
taskset -c 0-3 ../tools/bin/python load.py C drain ../runs/drain
