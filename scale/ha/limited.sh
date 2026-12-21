#!/bin/bash
# Only on a free, ephemeral GitHub-hosted Linux runner. No remote endpoints at runtime.
set -euo pipefail
test "$GITHUB_ACTIONS" = true
mkdir -p proof
ctx=$(mktemp -d)
cp ha/Cold.Dockerfile "$ctx/Dockerfile"
cp -r ha/adapter ha/cold.py ../experiments/five-whys/lab/runner.lock "$ctx/"
mkdir -p "$ctx/base/runner/vendor/fivewhys-agent" "$ctx/runtime"
cp -r ../experiments/five-whys/base/runner/backend "$ctx/base/runner/"
git -C .. archive 77d2a25c4d12b8cb2cd997f44533663b84a5e38a -- src desk-demo/runs.json README.md pyproject.toml | tar xf - -C "$ctx/base/runner/vendor/fivewhys-agent"
echo 77d2a25c4d12b8cb2cd997f44533663b84a5e38a >"$ctx/base/runner/vendor/fivewhys-agent/REVISION"
sed -n '/^download(){/,/^fi$/p' ../experiments/five-whys/base/runner/render-build.sh >"$ctx/pin.sh"
(cd "$ctx/runtime";QWEN_SIZE=0.5 bash -eu ../pin.sh;sha256sum weights.gguf llama-b7757/llama-server) | tee proof/build.txt
docker build -t fw-cold:proof "$ctx"
failed=0
for rep in 0 1 2;do
  versions='v19 v20 no-prefix copy-weights full-cpu'
  if test "$rep" = 1;then versions='full-cpu copy-weights no-prefix v20 v19';fi
  if test "${WIDE:-0}" = 1;then
    versions='v19 v20 serial-no-poll serial-wide wide'
    if test "$rep" = 1;then versions='wide serial-wide serial-no-poll v20 v19';fi
  fi
  for v in $versions;do
    cpu=0.10
    if test "$v" = full-cpu; then cpu=1.0; fi
    name=boot-$v-$rep
    code=0
    timeout 180 docker run -e REWRITTEN="${WIDE:-0}" --name "$name" --network none --cpus "$cpu" --memory 512m --memory-swap 512m --pids-limit 96 fw-cold:proof python -u cold.py "$v" "$rep" >>proof/cold-limit.jsonl || code=$?
    docker inspect -f '{{.Name}} {{.State.ExitCode}} {{.State.OOMKilled}} {{.HostConfig.NanoCpus}} {{.HostConfig.Memory}}' "$name" | tee -a proof/limits.txt
    docker rm -f "$name" >/dev/null
    if test "$code" != 0;then failed=$((failed+1));fi
    test $failed -lt 3
  done
done
python3 - <<'PY'
from pathlib import Path
import json,statistics
a=list(map(json.loads,Path('proof/cold-limit.jsonl').read_text().splitlines()))
for v in sorted({r['version'] for r in a}):
 print(v,[round(statistics.mean(x['wall'] for x in a if x['version']==v and x['q']==q)) for q in range(5)])
assert len(a)==75 and all(len({r['digest'] for r in a if r['q']==q})==1 for q in range(5))
PY
