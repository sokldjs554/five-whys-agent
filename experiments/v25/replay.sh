#!/usr/bin/env bash
# Run in a checkout. No production credentials or access required.
set -euo pipefail
dir=$(cd "$(dirname "$0")" && pwd)
root=$(git -C "$dir" rev-parse --show-toplevel)
src=11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb
tmp=$(mktemp -d /tmp/fivewhys-v25.XXXXXXXX)
echo "Outputs in $tmp"
cp -r "$dir"/. "$tmp/"
cd "$tmp"
sha256sum -c fixed.sha256
sha256sum -c probe.sha256
mkdir engine
git -C "$root" archive "$src" src deploy/v21/backend deploy/v20.1/backend desk-demo/runs.json scale/ha/gateway.mjs scale/ha/consumer.py | tar xf - -C engine
PYTHONPATH="$tmp/engine/src" python index.py
sha256sum -c index.sha256
: "${QWEN_HOME:?Set QWEN_HOME to the local V21 runtime}"
echo "5a3e55e478d84d87206309d9ef1da860a383495b9eccc627b991b63d6fe916fa  $QWEN_HOME/weights.gguf" | sha256sum -c -
if [[ "${1:-}" == --initial ]]; then
  patch -p0 < initial.patch
  bash run.sh v25 unseen
  for i in 1 2 3; do cmp "unseen-v25-$i.json" "$dir/initial/unseen-v25-$i.json"; done
  exit 0
fi
for data in cases unseen probe; do
  for mode in v24 v25; do
    bash run.sh "$mode" "$data"
  done
done
node test.mjs
python grounding.py
python summarize.py
for f in *-v2?-?.json; do cmp "$f" "$dir/$f"; done
