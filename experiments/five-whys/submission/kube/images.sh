#!/usr/bin/env bash
# Optional for a cluster whose kubelet can create pod sandboxes.
set -eu
cd "$(dirname "$0")"
ctx=$(mktemp -d)
cp Dockerfile worker.py api.mjs ../../lab/runner.lock "$ctx/"
cp -r ../../base/drizzle "$ctx/schema"
mkdir "$ctx/site"
cp -r ../site/worker "$ctx/site/"
cp -r ../../base/runner/backend "$ctx/backend"
cp -r ../../base/runner/vendor/fivewhys-agent/src "$ctx/src"
cp -rL ../../base/runner/runtime/llama-b7757 "$ctx/llama"
cp -L ../../base/runner/runtime/weights.gguf "$ctx/weights.gguf"
chmod -R a+rX "$ctx"
for name in api worker model; do
 tag="five-whys-lab/$name:v18"
 docker build --platform linux/amd64 --target "$name" --tag "$tag" "$ctx"
 docker save "$tag" | docker exec -i fw19-local ctr -n k8s.io images import --local --platform=linux/amd64 --snapshotter=native -
done
echo "Disposable image context in $ctx"
