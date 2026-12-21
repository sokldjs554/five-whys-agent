#!/bin/bash
# Run one extra C test admitting all 100 requests rather than rejecting overflow.
set -eu
cd "$(dirname "$0")"
export RUNPY="${RUNPY:-$PWD/../runner-env/bin/python}" QWEN_HOME="${QWEN_HOME:-$PWD/../base/runner/runtime}" BASE="${BASE:-$PWD/../base}"
export PORT=19720 CAP=100
mkdir -p ../runs
# Use a copy to prevent overriding V16 admission in normal or baseline tests.
tmp=$(mktemp -d "$PWD/../wide-XXXXXXXX")
cp engine.py queue.mjs load.py config.json "$tmp/"
cd "$tmp"
python3 - <<'PY'
from pathlib import Path
p=Path('queue.mjs')
s=p.read_text().replace("if(count>2)","source=source.replace('expires>?) < 25','expires>?) < 125');\nif(count>2)")
p.write_text(s)
p=Path('load.py')
p.write_text(p.read_text().replace(" elif mode=='cold':"," elif mode=='expanded':\n  for i in range(3):run(f'expand-{i+1}',100,seed=i)\n elif mode=='cold':"))
PY
taskset -c 0-3 ../tools/bin/python load.py C expanded ../runs/expanded
