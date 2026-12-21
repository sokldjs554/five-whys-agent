# 직접 재현하고 디버깅하기

## 1. Mac에서 모델 설치 없이 검산하기

터미널에서 별도 복제본을 쓴다. Python 3.10 이상이면 표준 라이브러리만으로 검산할 수 있다. 공개 입력은 합성 문항과 수치표다. 참가자별 원문과 비공개 평가 10건은 내려받지 않는다.

```bash
git clone --branch codex/v17-recheck-load-lab https://github.com/sokldjs554/five-whys-agent.git five-whys-review
cd five-whys-review
git rev-parse HEAD
cd experiments/five-whys/submission
python3 replay.py
```

- 끝에 public evaluations와 load cases가 출력되는지 확인한다. [CSV](results/quality.csv)에서 public과 all은 분모가 다르다. public 수치는 [합성 문항별 판정](results/predictions.csv)으로 다시 계산한다.
- 응답 시간 p95는 완료한 관측값을 오름차순으로 정렬하고 올림한 95% 위치를 뽑는다. 부하 표는 각 회차 p95의 평균을 내지 않는다. 공개된 [회차별 수치](results/cases.csv)로 합계와 TPS를 검산한다. 전체 요청별 로그가 있어야 부하의 통합 분위수를 새로 산출할 수 있다.
- 이 작업을 직접 실행한 뒤 커밋, OS, Python 버전, 명령과 마지막 출력 줄을 기록한다. 결과가 일치한 범위를 넘어 실제 모델이나 운영 배포를 직접 수행했다고 적지 않는다.

## 2. 검색 실패 따라가기

```bash
# submission 폴더
python3 - <<'PY'
import csv
for r in csv.DictReader(open('results/predictions.csv',encoding='utf-8-sig')):
    if r['batch']=='main' and r['rep']=='1' and r['case']=='Q03':
        print(r['level'],r['top5'],r['cited'],r['status'],r['passCheck'])
PY
node --input-type=module <<'JS'
import { assess } from "./site/worker/quality.mjs";
import { decide,normalize } from "./site/worker/policy.mjs";
for(const q of ["주문 처리 중 상류 서버 응답이 지연됐어","배송 서비스가 상류 서버 응답을 기다리다 504 발생"]) {
  console.log(q, normalize(q), assess(q).hold?.scopeReason, decide(assess,q,null,true).symptom);
}
JS
```

[기존 분류](site/worker/quality.mjs)의 named와 foreign을 확인한다. [새 분류](site/worker/policy.mjs)는 주문 맥락에 응답·대기 증상이 있을 때만 상류 서버라는 관계 표현을 바꾼다. 다른 서비스명과 시각은 지우지 않는다. Q03의 2번 구성은 로그·배포를 모두 회수해도 보류될 수 있다. 보고서 인용에 필요한 문장과 최종 검증 조건도 함께 살핀다.

## 3. UI와 재평가 회귀

Node 24와 npm을 사용한다. 설치와 빌드는 새 폴더에서 이루어진다. 소유자 인증 자료와 과거 평가 자료가 필요한 전체 호스팅 번들은 만들지 않는다.

```bash
bash verify-ui.sh
```

[재시도 검사](site/scripts/retry.cjs)에서 요청 ID가 처음부터 끝까지 같은지, 큐 포화와 분당 한도에서 실제 전송 횟수가 다른지 확인한다. JSDOM을 사용한 React 검사다. 실제 휴대전화 기기 시험은 포함하지 않는다.

## 4. Linux에서 Qwen과 검색 경로 재실행

CPU 0~4를 쓸 수 있는 Linux x86-64, Python 3.12, Node 24, curl, git, taskset이 필요하다. Mac의 기본 셸에서 실행하는 1~3단계와 구별한다. 실제 모델을 실행하려면 별도의 Linux x86-64 환경이 필요하다. 로컬 실행에는 클라우드 인증 정보가 필요하지 않다.

```bash
# submission 에서 시작
cd ..
bash prepare.sh
runner-env/bin/python -m pip install 'onnxruntime==1.32.0' 'tokenizers==0.23.3'
cd submission
export BASE="$PWD/../base" RUNPY="$PWD/../runner-env/bin/python"
export PYTHONPATH="$BASE/runner/vendor/fivewhys-agent/src"
export QWEN_HOME="$BASE/runner/runtime" PYTHONDONTWRITEBYTECODE=1
unset FIVEWHYS_WORKER_KEY PRIVATE EXTRA DEV_ONLY DESK_EMBEDDING_URL
node search/demo.mjs
node site/scripts/recheck-qwen.mjs
"$RUNPY" search/transfer.py
"$RUNPY" kube/local.py
```

[준비 스크립트](../prepare.sh)는 원본 커밋 77d2a25c의 소스와 서버 패키지를 구성하고 양자화 모델 및 공통 접두사 캐시를 준비한다. shallow clone이면 해당 커밋이 없어 실행이 실패한다. Qwen 가중치와 서버를 재사용하려면 다음 실행에서 준비 단계를 생략한다.

```bash
# ONNX 자산 준비. 다운로드 스크립트는 SHA-256을 확인한다.
export PATH="$PWD/../runner-env/bin:$PATH"
export DESK_ENCODER_DIR="$PWD/replay/model" DESK_ENCODER_PORT=19842
mkdir -p replay
bash ../../../scripts/serve_desk_embeddings.sh >replay/model.log 2>&1 &
encoder=$!
until curl -fsS http://127.0.0.1:19842/openapi.json >/dev/null 2>&1; do
  kill -0 "$encoder" || break
  sleep 2
done
kill "$encoder"
wait "$encoder" || true
bash search/research.sh
```

기존 출력이 있으면 새 복제본을 쓴다. [검색 계획](search/plan.json)과 [추가 문항](search/extra.json)의 해시는 실행 전에 확인된다. 원본 평가 때는 공개할 수 없는 10문항도 함께 처리했다. 공개 재실행에서는 제외되며 응답 시간과 캐시 상태는 동일하지 않을 수 있다.

```bash
"$RUNPY" -m pdb search/transfer.py
```

디버거에서 `b ranking.py:18`, `c`, `p scope`, `p item`, `n`, `q` 순서로 시각과 서비스 필터를 확인한다. 줄 번호가 달라지면 `l`로 현재 코드를 먼저 확인한다. 비교할 입력을 바꾸고 싶으면 별도 사본에서 수행한다. 원본 평가의 기대값은 보존한다.

## 5. Locust와 장애 구간

```bash
bash traffic/run.sh trial
bash traffic/run.sh compare
bash traffic/run.sh policy
bash traffic/run.sh rates
bash traffic/run.sh paced
bash traffic/run.sh soak
python3 traffic/summary.py replay/traffic replay/tables
```

각 명령은 전용 로컬 포트에서 독립 SQLite와 로컬 Qwen 서버를 띄운다. 모든 실험을 차례로 재현하면 30분 이상 걸린다. 이번 측정에서는 CPU를 나눠 일부 실험을 동시에 실행했다. 시간값은 절대적인 재현 기준이 아니다. `compare`의 k8은 보고서 후보 8건을 의미한다. Kubernetes 시험은 [별도 문서](kube/README.md)에 있다.

[Locust 클라이언트](traffic/load.py)에서 first와 code는 최초 응답과 최종 응답이다. `replay/traffic/edge-C-policy/raw.jsonl.gz`의 동일 request 값, cause, retry, secondCause를 확인한다. `audit.jsonl`에는 합성 작업을 획득한 횟수와 최종 저장 횟수가 남는다. 예상 대기 시간이 없으면 queueState의 최근 이력 수와 heartbeat를 함께 확인한다.

재현 기록에 커밋과 명령, 실행 환경, 기대한 값, 실제 관측값, 차이 원인을 각각 남긴다. 운영 서비스 주소를 실험 대상으로 지정하지 않는다.

## 6. 공개 소스와 30분 시험 검산

submission 폴더에서 실행한다. macOS와 Linux에서 아래 첫 명령을 쓸 수 있다. shasum이 없는 Linux라면 sha256sum -c results/source.sha256을 실행한다.

```bash
shasum -a 256 -c results/source.sha256
python3 - <<'PY'
import csv, math, statistics
with open('results/sustained.csv') as f:
    rows = list(csv.DictReader(f))
times = sorted(float(r['latencyMs']) for r in rows)
assert len(rows)==721 and len({r['seq'] for r in rows})==721
assert all(r['modelCalls']==r['quality']=='1' for r in rows)
print('mean, p95 (ms)', statistics.mean(times), times[math.ceil(len(rows)*.95)-1])
PY
python3 results/chart.py
git diff -- results/pressure.svg results/search.svg
```

마지막 명령이 빈 결과면 그래프가 일치한다. 공개 배포와 대조할 때는 /api/session에서 release 값만 확인하고 브라우저의 식별자나 쿠키를 복사해 공개하지 않는다. 이 조회로는 서버의 실제 가중치 파일까지 검증할 수 없다.
