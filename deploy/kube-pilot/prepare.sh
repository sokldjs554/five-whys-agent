#!/usr/bin/env bash
# An empty cache contains no production data. Only source and model assets persist.
set -euo pipefail
umask 022
cd /cache
rev=11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb
if [[ -f ready ]] && sha256sum --check --quiet ready; then
  echo 'asset-cache verified'
  exit 0
fi
# A retry after an interrupted init can reuse only fully verified files.
fetch() {
  curl -fsSL --retry 3 --connect-timeout 15 --max-time 240 "$1" -o "$2.part"
  echo "$3  $2.part" | sha256sum -c -
  mv "$2.part" "$2"
}
mkdir -p app runtime
curl -fsSL --retry 3 --max-time 120 "https://codeload.github.com/sokldjs554/five-whys-agent/tar.gz/$rev" -o /tmp/source.tgz
tar xzf /tmp/source.tgz -C app --strip-components=1 "five-whys-agent-$rev"/{src,deploy/v21,deploy/v20.1,scale/ha/gateway.mjs,scale/ha/consumer.py,desk-demo/runs.json,README.md,pyproject.toml}
(
  cd app
  echo 'c34bb1bc765d767a8eadb3c7610f3add26398c3b0fa426d7acfb07b1cc4e3cfe  deploy/v21/SHA256SUMS' | sha256sum -c -
  sha256sum --check --quiet deploy/v21/SHA256SUMS
  python deploy/v21/manifest.py
)
python -m venv --clear env
env/bin/python -m pip install -q --no-cache-dir ./app'[desk-cache]' fastapi==0.141.1 uvicorn==0.52.1 httpx==0.28.1
cd runtime
fetch https://github.com/ggml-org/llama.cpp/releases/download/b7757/llama-b7757-bin-ubuntu-x64.tar.gz /tmp/llama.tgz e9f35bcb45d00ea44df60891f0d67c1c726b428ef056015fe67f7aaf0c04499c
tar xzf /tmp/llama.tgz
fetch https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_0.gguf /cache/runtime/raw.gguf 7671c0c304e6ce5a7fc577bcb12aba01e2c155cc2efd29b2213c95b18edaf6ed
llama-b7757/llama-quantize --allow-requantize --pure /cache/runtime/raw.gguf weights.gguf Q4_0 2 >/tmp/quant.log 2>&1
llama-b7757/llama-server --version
unlink /cache/runtime/raw.gguf
cd ..
env/bin/python -c 'from backend import hosted,dispatch;import uvicorn'
sha256sum runtime/{weights.gguf,llama-b7757/llama-server} app/deploy/v21/SHA256SUMS env/pyvenv.cfg >ready.tmp
mv ready.tmp ready
