# 실행과 재현

## 보존 원본으로 검산

저장소 루트에서 시작한다. Python 3.12와 sha256sum이 필요하다. 기존 파일이 없는 새 replay 디렉터리에서 실행한다.

```bash
cd experiments/five-whys/validation
(cd raw && sha256sum -c SHA256SUMS)
(cd ../results/raw && sha256sum -c SHA256SUMS)
mkdir replay
for archive in ../results/raw/*.zip raw/*.zip; do
  python3 -m zipfile -e "$archive" replay
done
python3 search/score.py replay/probes replay/search
cmp results/synthetic.csv replay/search/synthetic.csv
python3 load/measure.py replay/runs replay/load
cmp results/load/bursts.csv replay/load/bursts.csv
cmp results/load/arrival.csv replay/load/arrival.csv
```

공개 검색 원본은 각 조건의 신규 50문항을 각각 3회 실행한 750개 기록이다. 비공개 10문항 150개 실행은 제외하므로 공개 재집계의 metrics.csv에는 combined와 paired가 없다. 원본 각 행에 검색 후보와 최종 답변, 소요 시간, 도구 호출과 모델 사용량을 함께 기록했다. 참여자 자료를 Git에 넣지 않는다.

## 실제 모델로 재실행

리눅스 x86-64, Python 3.12, Node 24, taskset, curl과 CPU 0~4를 사용한다. 모델 다운로드와 설치에 네트워크가 필요하다. 저장소 루트의 고정 커밋을 읽을 수 있어야 한다. 기존 결과를 덮어쓰지 않는 별도 복제본에서 실행한다.

```bash
cd experiments/five-whys
bash prepare.sh
bash site/test.sh
node validation/search/checks.mjs
runner-env/bin/python -m pip install 'onnxruntime==1.32.0' 'tokenizers==0.23.3' 'redis==6.4.0' pytest
export PYTHONPATH="$PWD/base/runner/vendor/fivewhys-agent/src"
export PATH="$PWD/runner-env/bin:$PATH"
export DESK_ENCODER_DIR="$PWD/validation/replay-model" DESK_ENCODER_PORT=19842
export TOKENIZERS_PARALLELISM=false OPENBLAS_NUM_THREADS=1
taskset -c 4 bash ../../scripts/serve_desk_embeddings.sh >encoder.log 2>&1 &
encoder=$!
until curl -fsS http://127.0.0.1:19842/openapi.json >/dev/null; do
  kill -0 "$encoder" || exit 1
  sleep 2
done
mkdir -p validation/replay/new
for level in 0 1 2 3 4; do
  taskset -c 4 python validation/search/run.py "$level" "validation/replay/new/$level.jsonl"
done
python validation/search/score.py validation/replay/new validation/replay/new-summary
kill "$encoder"
taskset -c 4 python validation/search/graph.py >validation/replay/graph.jsonl
```

- [MiniLM 다운로드 스크립트](../../../scripts/serve_desk_embeddings.sh)가 ONNX와 토크나이저의 SHA-256을 확인한다. 모델은 paraphrase-multilingual-MiniLM-L12-v2, revision e8f8c211226b894fcb81acc59f3b34ba3efd5f42다. 검증 때는 임베딩 서버용 가상 환경을 분리했다.
- Qwen2.5-0.5B-Instruct pure Q4_0, llama.cpp b7757, CPU 1스레드, seed 42, temperature 0, 모델 슬롯 2개를 썼다. DESK_EMBEDDING_URL은 실험 단계별로만 선택한다. PRIVATE와 DEV_ONLY는 공개 재현에서 설정하지 않는다.
- 비교는 회차마다 고정 순서다. 사전 준비 요청 1개를 제외하고 답변 캐시를 우회한다. 개별 실행 시간이 동일할 필요는 없다. 내부 SQLite, 모델, MCP와 포트 19830~19831, 19842, 19844, 19849만 사용한다.

## 부하와 회귀 검사

```bash
# experiments/five-whys 에서 실행
bash run.sh matrix
bash run.sh soak
bash run.sh verify
bash run.sh expanded
bash run.sh fenced
bash run.sh repeat
bash run.sh drain
bash validation/load/fill.sh
mkdir validation/replay/joined
cp -r runs/. validation/replay/joined/
cp -r validation/runs/. validation/replay/joined/
python validation/load/measure.py validation/replay/joined validation/replay/combined
```

기준 A~E와 지속·장애 시험의 시간 배치는 [이전 재현 안내](../README.md)에 있다. 추가 F~I 측정 때 검색 실험은 CPU 4, 부하 시험은 0~3에 고정했으나 전체 CPU 할당량은 공유했다. Redis 회귀 검사는 보존할 자료가 없는 임시 소켓만 사용한다.

```bash
# experiments/five-whys 에서 실행
sock="$PWD/validation/replay/test.sock"
tools/lib/python3.12/site-packages/redislite/bin/redis-server --port 0 --unixsocket "$sock" --unixsocketperm 700 --save '' --appendonly no &
pid=$!
export DESK_TEST_REDIS_URL="unix://$sock?db=15"
cd ../..
python -m pytest -p no:cacheprovider -q tests/test_{desk_cache,desk_embeddings,desk_engine,desk_compare_http,rag,mcp_server,desk_jobs,review_regressions}.py
kill "$pid"
```
