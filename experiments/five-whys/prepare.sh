#!/bin/bash
set -eu
cd "$(dirname "$0")"
root=$PWD
sha=77d2a25c4d12b8cb2cd997f44533663b84a5e38a
git cat-file -e "$sha^{tree}"
target="$root/base/runner/vendor/fivewhys-agent"
mkdir -p "$target"
git -C "$(git rev-parse --show-toplevel)" archive "$sha" -- pyproject.toml README.md src desk-demo/runs.json | tar xf - -C "$target"
echo "$sha" >"$target/REVISION"
python3.12 -m venv tools
tools/bin/python -m pip install -r lab/locust.lock
python3.12 -m venv runner-env
source runner-env/bin/activate
python -m pip install -r lab/runner.lock
cd base/runner
# Use the same signed-by-digest model files as the V16 runner, then build its static prefix.
export QWEN_SIZE=0.5 LOCAL_QWEN_PORT=19790
bash render-build.sh
sha256sum runtime/weights.gguf runtime/llama-b7757/llama-server
