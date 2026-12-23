#!/usr/bin/env bash
# From a full clone. Set QWEN_HOME to an absolute local path.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(git -C "$here" rev-parse --show-toplevel)
sha=11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb
scratch=$(mktemp -d /tmp/v25-lab.XXXXXXXX)
echo "$scratch"
cp -r "$here"/../v25/. "$scratch/"
cp "$here"/{run.py,measure.mjs,plans.py,plan.patch,summary.py} "$scratch/"
cd "$scratch"
mkdir engine
git -C "$root" archive "$sha" src deploy/v21/backend deploy/v20.1/backend desk-demo/runs.json scale/ha/gateway.mjs scale/ha/consumer.py | tar xf - -C engine
cp -r engine candidate
patch -p1 -d candidate < plan.patch
unset FIVEWHYS_WORKER_KEY STREAM_URL
export QWEN_SIZE=0.5 RENDER_GIT_COMMIT="$sha" OPENBLAS_NUM_THREADS=1
: "${QWEN_HOME:?missing V21 runtime}"
echo "5a3e55e478d84d87206309d9ef1da860a383495b9eccc627b991b63d6fe916fa  $QWEN_HOME/weights.gguf" | sha256sum -c -
sha256sum -c fixed.sha256
sha256sum -c probe.sha256
PYTHONPATH=engine/src python index.py
sha256sum -c index.sha256
datasets="cases unseen probe"
if [[ ${1:-} == --burst ]];then
 datasets=burst
 python -c 'import json; print(json.dumps(json.load(open("cases.json"))[:12],ensure_ascii=False))' > burst.json
fi
if [[ ${1:-} == --fresh ]];then
 datasets=fresh
 cp "$here"/fresh.{json,sha256} .
 sha256sum -c fresh.sha256
fi
if [[ ${1:-} == --scope ]];then
 cp "$here"/{fresh,challenge}.{json,sha256} .
 sha256sum -c fresh.sha256
 sha256sum -c challenge.sha256
 cp v25/insight.mjs original
 patch -p1 < "$here/scope.patch"
 mv v25/insight.mjs revised
 datasets="challenge fresh cases unseen probe"
fi
for data in $datasets; do
 if [[ ${1:-} == --scope ]];then cp revised v25/insight.mjs;fi
 node evaluate.mjs v25 plan "$data"
 for rep in 1 2 3; do
  order="base reuse"
  if [[ $rep == 2 ]];then order="reuse base";fi
  if [[ ${1:-} == --scope ]];then
    order=revised
    if [[ $data == challenge ]];then order="original revised";fi
  fi
  for mode in $order; do
   if [[ ${1:-} == --scope ]];then
    cp "$mode" v25/insight.mjs
    node evaluate.mjs v25 plan "$data"
   fi
   dir=engine
   if [[ $mode == reuse ]];then dir=candidate;fi
   ds=$(mktemp -d "$scratch/socket.XXXXXXXX")
   redis-server --port 0 --unixsocket "$ds/r.sock" --unixsocketperm 700 --dir "$ds" --save "" --appendonly no > "$ds/log" 2>&1 &
   pid=$!
   trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
   for n in {1..100};do test -S "$ds/r.sock" && break; sleep .05;done
   STREAM_URL="unix://$ds/r.sock" PYTHONPATH="$PWD/$dir/deploy/v21:$PWD/$dir/src" python -u run.py "$mode" "$data" "$rep"
   kill "$pid" && wait "$pid"
   trap - EXIT
   node evaluate.mjs v25 score "$data"
   if [[ ${1:-} == --scope ]];then
    cp "$data-v25.scores.json" "$data-$mode-$rep.json"
    cp "$data-v25.raw" "$data-$mode-$rep.raw"
   else
    node measure.mjs "$mode" "$data" "$rep"
   fi
  done
 done
done
if [[ ${1:-} == --scope ]]; then
 python "$here/scope.py" "$scratch"
elif [[ $datasets == fresh ]]; then
  python -c 'import glob,json; a=[json.load(open(p)) for p in sorted(glob.glob("fresh-*-?.json"))];assert len(a)==6 and all(len(x)==20 for x in a);print([[r["case"] for r in x if not r["pass"]] for x in a])'
else
  python summary.py trials.jsonl "${1:-}"
fi
