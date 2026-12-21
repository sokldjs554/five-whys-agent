#!/bin/bash
# Isolated replay. Requires Python 3.12 with the project installed, git history and local model files.
set -euo pipefail
root=$PWD
out=$(mktemp -d)
export QWEN_HOME=$(realpath "${QWEN_HOME:?Set QWEN_HOME to the absolute directory containing weights.gguf and llama-b7757}")
test -x "$QWEN_HOME/llama-b7757/llama-server"
echo "5a3e55e478d84d87206309d9ef1da860a383495b9eccc627b991b63d6fe916fa  $QWEN_HOME/weights.gguf" | sha256sum -c -
base=77d2a25c4d12b8cb2cd997f44533663b84a5e38a
worker=f865bf5028e65a9b0eb979ea19cc671583e856e9
git cat-file -e "$worker^{commit}" || { echo 'Fetch origin codex/genos-v20 first'; exit 1; }
export OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
unset FIVEWHYS_WORKER_KEY
for condition in baseline candidate; do
    dir=$out/$condition
    mkdir -p "$dir/vendor/fivewhys-agent"
    git archive "$base" src pyproject.toml README.md desk-demo/runs.json | tar xf - -C "$dir/vendor/fivewhys-agent"
    echo "$base" > "$dir/vendor/fivewhys-agent/REVISION"
    if [ "$condition" = baseline ]; then
        git archive "$worker:experiments/five-whys/base/runner" backend | tar xf - -C "$dir"
        git archive "$worker:scale/ha/adapter" backend | tar xf - -C "$dir"
        src=$dir/vendor/fivewhys-agent/src
    else
        bash scripts/evidence/package.sh "$out/adapter.tar.gz"
        tar xzf "$out/adapter.tar.gz" -C "$dir"
        (cd "$dir"; sed '/^python -m pip/,$d' render-build.sh | bash -e)
        src=$dir/release/src
    fi
    (cd "$dir"; PYTHONPATH="$dir:$src" python "$root/scripts/evidence/compare_worker.py") > "$out/$condition.jsonl"
done
echo "$out"
