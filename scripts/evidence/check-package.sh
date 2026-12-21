#!/bin/bash
set -euo pipefail
root=$PWD
tmp=$(mktemp -d)
bash scripts/evidence/package.sh "$tmp/worker.tar.gz"
git init -q "$tmp"
mkdir -p "$tmp/investigator/vendor/fivewhys-agent"
git archive 77d2a25c4d12b8cb2cd997f44533663b84a5e38a src pyproject.toml README.md desk-demo/runs.json | tar xf - -C "$tmp/investigator/vendor/fivewhys-agent"
git archive af7c8f0b14042eb6a86fb64daf11cac82bc200a6 src | tar xf - -C "$tmp"
cd "$tmp/investigator"
tar xzf ../worker.tar.gz
sed '/^python -m pip/,$d' render-build.sh | bash -e
diff -qr release/src ../src
PYTHONPATH="$PWD:$PWD/release/src" python - <<'PY'
from backend.phase import prepare
for text, digit in [('주문 서비스 request_id=504 장애 원인','0'), ('주문 서비스 HTTP 504 오류 원인','3')]:
    p = prepare(dict(question=text,service='전체 서비스'), 'test')
    assert f'[{digit}]' in p['payload']['grammar'],p
PY
