#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3 make.py
git diff --exit-code -- Dockerfile
docker build -t fw-cpu-check - < Dockerfile
cid=$(docker run --rm -d --cpus=2 --memory=2g -p 127.0.0.1::7860 fw-cpu-check)
trap 'docker logs --tail 12 "$cid"; docker stop "$cid" >/dev/null' EXIT
for trial in 1 2; do
  if [[ $trial == 2 ]]; then docker restart "$cid" >/dev/null;fi
  url="http://$(docker port "$cid" 7860/tcp)"
  echo "trial $trial $url"
  for i in {1..45};do
    if curl -fs "$url/health" | grep -q '"ready":true'; then break;fi
    sleep 1
  done
  curl -fs "$url/health" | grep -q '"ready":true'
  python3 verify.py "$url" "$RUNNER_TEMP/rep-$trial"
done
python3 - "$RUNNER_TEMP" <<'PY'
import json,sys
from pathlib import Path
for code in json.loads(Path('menu.json').read_text()):
    x,y=[json.loads((Path(sys.argv[1])/f"rep-{i}"/(code+'.json')).read_text()) for i in (1,2)]
    assert x["boot"]!=y["boot"]
    for field in ["points","summary","sources","status"]:
        assert x["result"][field] == y["result"][field],(field,code)
print("restarted: 7/7 answers and citations match across independent processes")
PY
