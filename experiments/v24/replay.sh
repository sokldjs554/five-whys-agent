#!/usr/bin/env bash
# Run from a full git clone with the V21 Python dependencies and Redis 7 installed.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(git -C "$here" rev-parse --show-toplevel)
src=11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb
baseline=$src
scratch=$(mktemp -d /tmp/fivewhys-intent.XXXXXXXX)
echo "Outputs in $scratch"
cd "$scratch"
cp "$here"/*.{json,py,mjs,sha256,patch} .
mv comparison.json expected.json
sha256sum -c fixed.sha256
mkdir -p engine base/worker
git -C "$root" archive "$src" src deploy/v21/backend deploy/v20.1/backend desk-demo/runs.json scale/ha/gateway.mjs scale/ha/consumer.py | tar xf - -C engine
for f in quality policy; do
  git -C "$root" show "$baseline:docs/desk/evidence-validation/$f.mjs" > "base/worker/$f.mjs"
done
patch -d base -p1 < align.patch
cp -R base trial
patch -d trial -p1 < candidate.patch
echo '2dba84539dadefa235394c70c46ca69bbba627872edd9c20f22e18b361935d56  base/worker/quality.mjs' | sha256sum -c -
echo 'bb4e9bfe1eb8f5d87c2a7a9fa5391061ad4cab318d6a5e58250d4f92d3b09286  trial/worker/quality.mjs' | sha256sum -c -
unset FIVEWHYS_WORKER_KEY STREAM_URL
export PYTHONPATH="$PWD/engine/deploy/v21:$PWD/engine/src" QWEN_SIZE=0.5 OPENBLAS_NUM_THREADS=1 RENDER_GIT_COMMIT="$src"
# Only adapt the two local path literals after checking the frozen original.
sed -e 's|/workspace/work/audit21/.venv/bin/python|python|g' -e 's|/workspace/work/audit21/src|engine/src|g' check.mjs > portable.mjs
for m in base trial; do
  node portable.mjs "$m" > "$m.fixture.json"
  node plan.mjs "$m"
done
if [[ "${1:-}" == --fixtures ]]; then exit 0; fi
: "${QWEN_HOME:?Set QWEN_HOME to the absolute V21 runtime directory}"
test -x "$QWEN_HOME/llama-b7757/llama-server"
test -s "$QWEN_HOME/weights.gguf"
for n in 1 2 3; do
  mkdir "rep-$n"
  for m in base trial;do
    d=$(mktemp -d /tmp/fw24.XXXXXXXX)
    redis-server --port 0 --unixsocket "$d/r.sock" --unixsocketperm 700 --dir "$d" --save "" --appendonly no > "$d/log" 2>&1 &
    pid=$!
    trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
    for tick in {1..100}; do test -S "$d/r.sock" && break; sleep 0.05; done
    test -S "$d/r.sock"
    STREAM_URL="unix://$d/r.sock" python verify.py "$m"
    kill "$pid" && wait "$pid"
    trap - EXIT
    node score.mjs "$m"
    cp "$m.raw" "$m.evaluated.json" "rep-$n/"
  done
done
python verify-records.py .
diff -u expected.json comparison.json
