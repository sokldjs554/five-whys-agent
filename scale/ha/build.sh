#!/usr/bin/env bash
# Run from scale. No production credentials, hosted archives or participant files.
set -euo pipefail
work=$(mktemp -d)
cp ha/Dockerfile ha/gateway.mjs ha/consumer.py ha/package*.json ../experiments/five-whys/lab/runner.lock "$work/"
cp -r ../experiments/five-whys/submission/site/worker "$work/worker-js"
cp -r ../experiments/five-whys/base/runner/backend "$work/backend"
sha=77d2a25c4d12b8cb2cd997f44533663b84a5e38a
mkdir -p "$work/vendor/fivewhys-agent"
git -C .. archive "$sha" -- src desk-demo/runs.json | tar xf - -C "$work/vendor/fivewhys-agent"
echo "$sha" >"$work/vendor/fivewhys-agent/REVISION"
here=$PWD
cd "$work"
if [ -n "${QWEN_HOME:-}" ];then
 cp -rL "$QWEN_HOME/llama-b7757" .
 cp -L "$QWEN_HOME/weights.gguf" .
else
 export QWEN_SIZE=0.5
 sed -n '/^download(){/,/^fi$/p' "$here/../experiments/five-whys/base/runner/render-build.sh" > pinned.sh
 bash -eu pinned.sh
fi
sha256sum weights.gguf llama-b7757/llama-server
chmod -R a+rX .
for service in api worker model; do
 docker build --target "$service" -t "fw-$service:proof" .
 docker image inspect --format '{{.Id}} {{.Size}}' "fw-$service:proof"
done
docker pull redis:7.4-alpine
kind load docker-image --name proof fw-api:proof fw-worker:proof fw-model:proof redis:7.4-alpine
