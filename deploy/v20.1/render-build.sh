#!/bin/bash
set -euo pipefail
umask 022
# Verify the pinned platform checkout and the reviewed release inputs separately.
if test -f evidence.sha256; then
    sha256sum -c evidence.sha256
    cp -R vendor/fivewhys-agent release
    (cd release && export GIT_CEILING_DIRECTORIES="$(dirname "$PWD")" && git apply --check ../evidence.patch && git apply ../evidence.patch)
    sha256sum -c release.sha256
    cp evidence.revision release/REVISION
fi
mkdir -p runtime
python -m pip install --no-cache-dir -r requirements.txt
cd runtime
download(){
    curl -fsSL --retry 3 --retry-delay 4 -o "$2" "$1"
    echo "$3  $2" | sha256sum --check
}
download https://github.com/ggml-org/llama.cpp/releases/download/b7757/llama-b7757-bin-ubuntu-x64.tar.gz llama.tar.gz e9f35bcb45d00ea44df60891f0d67c1c726b428ef056015fe67f7aaf0c04499c
tar -xzf llama.tar.gz
case "$QWEN_SIZE" in
  0.5) download https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_0.gguf weights.gguf 7671c0c304e6ce5a7fc577bcb12aba01e2c155cc2efd29b2213c95b18edaf6ed ;;
  1.5) download https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf weights.gguf 6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e ;;
  *) exit 2 ;;
esac
./llama-b7757/llama-server --version
if [[ "$QWEN_SIZE" == "0.5" ]]; then
    # The official Q4_0 distribution leaves the large output head at Q8.
    ./llama-b7757/llama-quantize --allow-requantize --pure weights.gguf compact.gguf Q4_0 2 >quantization.log 2>&1
    mv compact.gguf weights.gguf
    test "$(stat -c %s weights.gguf)" -lt 365000000
fi
# The public instructions are immutable within the pinned model build.
cd ..
python -m backend.build_prefix
