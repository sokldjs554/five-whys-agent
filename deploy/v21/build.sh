#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
python deploy/v21/manifest.py
sha256sum --check --quiet deploy/v21/SHA256SUMS
python -m pip install --no-cache-dir '.[desk-cache]' fastapi==0.141.1 uvicorn==0.52.1 httpx==0.28.1
export PYTHONPATH="$PWD/deploy/v21:$PWD/src"
python -c 'from backend import hosted, dispatch, review; from fivewhys.desk import engine'
# The unchanged, checksummed model build also checks every downloaded artifact.
mkdir -p runtime
sed -n '/^cd runtime$/,$p' deploy/v20.1/render-build.sh | bash -euo pipefail
test -s runtime/weights.gguf
test -x runtime/llama-b7757/llama-server
