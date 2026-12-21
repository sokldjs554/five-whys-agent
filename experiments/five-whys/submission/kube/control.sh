#!/usr/bin/env bash
# Disposable cluster only. Abort if this namespace already exists.
set -euo pipefail
cd "$(dirname "$0")"
k() { docker exec -i fw19-local kubectl "$@"; }
k get nodes
k create namespace fw19
openssl rand -hex 32 | tr -d '\n' | k -n fw19 create secret generic lab-auth --from-file=worker=/dev/stdin
k apply -f - <lab.yaml
sleep 12
k -n fw19 get deployment,svc,secret,configmap,hpa
k -n fw19 get pods -o wide
k -n fw19 scale deployment worker --replicas=3
sleep 8
k -n fw19 get pods -l app=worker -o wide
p=$(k -n fw19 get pods -l app=worker -o jsonpath='{.items[0].metadata.name}')
k -n fw19 delete pod "$p" --wait=false
sleep 12
k -n fw19 get pods -l app=worker -o wide
k -n fw19 get deployment,svc,hpa,endpoints
k -n fw19 get events --field-selector type=Warning --sort-by=.lastTimestamp | tail -6
