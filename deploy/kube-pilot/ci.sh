#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
k=(kubectl -n fw-isolated)
trap '"${k[@]}" get events --sort-by=.lastTimestamp | tail -25; for c in assets api redis;do "${k[@]}" logs deploy/fw-lab -c "$c" --tail=25 || true;done' EXIT
if [[ ${PLATFORM:-kind} == k3s ]]; then
  source ./k3s-ci.sh
else
  kind create cluster --name fw-isolated --wait 120s
fi
kubectl get nodes
bash install.sh ci | tee /tmp/first
"${k[@]}" logs deploy/fw-lab -c assets | tail -8
start=$SECONDS
pod=$("${k[@]}" get pod -l app=fw-lab -o name)
"${k[@]}" delete "$pod" --wait=true
"${k[@]}" rollout status deploy/fw-lab --timeout=300s
"${k[@]}" wait --for=condition=Ready pods -l app=fw-lab --timeout=240s
echo "readyAfterSeconds=$((SECONDS-start))"
"${k[@]}" logs deploy/fw-lab -c assets | grep 'asset-cache verified'
"${k[@]}" exec deploy/fw-lab -c api -- /cache/env/bin/python /pilot/probe.py | tee /tmp/second
echo "verifiedAfterSeconds=$((SECONDS-start))"
python3 - <<'PY'
import json
a,b=[json.loads(open('/tmp/'+x).read().strip().splitlines()[-1]) for x in ('first','second')]
assert a.pop('boot')!=b.pop('boot')
for k in ('elapsedMs','inferenceMs'):
    a.pop(k);b.pop(k)
assert a==b,(a,b)
print('New process, same citation IDs, two independent synthetic investigations.')
PY
