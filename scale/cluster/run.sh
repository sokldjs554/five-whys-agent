#!/usr/bin/env bash
set -euo pipefail
test "$(kubectl config current-context)" = kind-proof
mkdir -p proof
kubectl create namespace fw-proof
export LAB_KEY=$(openssl rand -hex 32)
printf '::add-mask::%s\n' "$LAB_KEY"
printf '%s' "$LAB_KEY" | kubectl -n fw-proof create secret generic proof-auth --from-file=token=/dev/stdin
kubectl -n fw-proof get pods -w >proof/transitions.txt &
watcher=$!
kubectl apply -f cluster/lab.yaml
curl --retry 3 -fsSL https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.7.2/components.yaml -o proof/metrics.yaml
kubectl apply -f proof/metrics.yaml
kubectl -n kube-system patch deployment metrics-server --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
for d in broker api model worker; do kubectl -n fw-proof rollout status deploy/$d --timeout=160s;done
kubectl -n fw-proof get endpoints,services,deployments -o wide | tee proof/services.txt
kubectl -n fw-proof port-forward svc/api 19090:9090 >proof/forward.log 2>&1 &
forward=$!
trap 'kill "$watcher" "$forward" || true' EXIT
sleep 2
python3 cluster/verify.py
