#!/usr/bin/env bash
# Run from scale. No production credentials, hosted archives or participant files.
set -euo pipefail
work=$(mktemp -d)
cp cluster/Dockerfile gateway.mjs consumer.py package*.json ../experiments/five-whys/lab/runner.lock "$work/"
cp -r ../experiments/five-whys/submission/site/worker "$work/worker-js"
cp -r ../experiments/five-whys/base/runner/backend "$work/backend"
sha=77d2a25c4d12b8cb2cd997f44533663b84a5e38a
mkdir -p "$work/vendor/fivewhys-agent"
git -C .. archive "$sha" -- src desk-demo/runs.json | tar xf - -C "$work/vendor/fivewhys-agent"
echo "$sha" >"$work/vendor/fivewhys-agent/REVISION"
cd "$work"
chmod -R a+rX .
for service in api worker; do
 docker build --target "$service" -t "fw-$service:v19" .
done
kind load docker-image --name proof fw-api:v19 fw-worker:v19
