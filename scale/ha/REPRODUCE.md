# 직접 확인과 재현

## 3분 시연

1. 0:00–0:40　[저장된 조사](https://five-whys-ai.ykh13571.chatgpt.site/#examples/v25-timeline)에서 배포와 504 로그 인용을 연다. 원문 시각을 대조한다. 5 Whys의 가설과 시간순 관측값을 구분한다. 이 화면은 저장된 예제로, 워커가 꺼져 있어도 열린다.
2. 0:40–1:15　[실습](https://five-whys-ai.ykh13571.chatgpt.site/practice)에서 심화를 고르고 가설과 추가로 확인할 증거를 적는다. 판단을 보류한 저장 기록과 비교한다.
3. 1:15–2:10　[공개 조사](https://five-whys-ai.ykh13571.chatgpt.site/)에서 “주문 장애 504 원인을 5 Whys로 분석하고 시간순 타임라인도 보여 줘. (개발자 테스트)”를 한 번만 보낸다. 큐 순번·실제 단계·근거를 확인한다. 예비 로그와 최종 답변을 구분한다. [GPU 조사와 저장 자료 대조의 차이](../../experiments/v25-runtime/zerogpu/README.md)를 확인한다. 첫 기동이 지연되면 조사 기록에서 나중에 연다. 공개 서버에는 자동 부하를 보내지 않는다.
4. 2:10–3:00　[Qwen의 도구 선택과 MCP 결과](../../experiments/v25-runtime/zerogpu/gateway.json)에서 `choice`와 `plan`을 찾는다. [오류 주입 테스트](../../tests/test_zerogpu_replay.py)에서 존재하지 않는 인용 999를 거부하는지 확인한다. [로컬 재현](../../experiments/v25-runtime/zerogpu/README.md#인용-검증-실패를-재현하는-방법)은 현재 브랜치의 루트에서 실행한다.

## 이전 V20 인프라 실험

[동일 부하 비교](results/pair.csv)의 sent·complete·pct429를 확인한다. [노드와 PVC](results/drain/events.jsonl)에서 evacuated와 pvc-restored를 찾고 [복제 손실](results/durability.jsonl)의 ha-disconnected와 ha-wait를 대조한다.

## 모델 없이 원자료 검산

```bash
git clone --branch codex/genos-v20 https://github.com/sokldjs554/five-whys-agent.git
cd five-whys-agent/scale
bash ha/check-worker.sh
python3 report.py ha/results/local
python3 ha/verify.py
python3 ha/figures.py
(cd ha/results && sha256sum --check SHA256SUMS)
git diff --exit-code -- ha/results
```

- Linux, GNU tar 및 Python 3.12 기준이다. [검산기](verify.py)는 각 반복의 클라이언트 원본으로부터 nearest-rank 분위수를 계산한다. 처리량은 총 완료 수를 반복 구간 길이 합으로 나눈다. steady의 46회는 0초와 30초에 보낸 건을 모두 포함한다. 발행률 1.5건/초와 근소한 차이가 난다.
- 실제 Qwen 요청은 캐시를 사용하지 않는다. 두 질문을 교대로 보낸다. 첫 질문은 504 설명과 변경 2번, 로그 인용을 요구한다. 비교 질문은 공통점과 차이점 및 정확히 두 보고서 ID를 요구한다. 완료·모델 1회·토큰·응답 내용·참조 검사는 [실행 시](spikes.py) 수행한다. 원본에는 전체 생성 텍스트 대신 통과 여부, 응답 상태와 인용 키가 남는다. 검산기는 ID·호출 수·저장·인용을 재확인한다. 무모델 작업은 ID가 동일하게 되돌아오는지 검사한다. 시나리오 범위를 넘는 일반 품질 지표로 해석하지 않는다.
- 1시간 시험은 제출 2초 간격, 0초와 3,600초 포함 1,801건이다. background만 지속 부하로 센다. 별도 probe는 첫 획득을 지연시켜 재할당을 검증한다. 각 시점의 장애 전·후 15초 및 장애 구간에 대해 요청 발행 기준 품질과 완료 시각 기준 TPS를 [windows.csv](results/windows.csv)에 구분한다. 해당 구간에 요청이 없으면 비율을 추정하지 않는다.
- 큐는 마지막 획득까지의 대기이고 재획득 지연도 포함할 수 있다. HTTP 5xx·429·통신 실패는 재시도 중간 응답도 센다. 1초 간격 통계 요청은 실패 샘플과 최대 지연을 보여 주며, 개별 중단의 정확한 초 단위 시작·종료 시각은 확정할 수 없다. Qwen 응답 중단과 통계 엔드포인트 중단은 다르다.
- [격리 로컬](results/local/) CPU는 프로세스 CPU 시간으로 코어 하나 사용 시 100%다. Kind는 kubectl top pods의 전체 앱 millicores, 메모리는 MiB 합계다. 순간 실험은 반복 직후 1회, 장시간 실험은 약 15초 간격이다. Metrics Server 지연과 재시작 중 누락이 있어 순간 최고치로 쓰지 않는다. Kubernetes 시스템·호스트·클라이언트 비용은 빠진다.
- [수집기](store.py)는 합성 요청과 허용한 Kubernetes 리소스 출력만 보존한다. 운영 DB·사용자 입력·초대 코드·세션·인증 정보·원본 컨테이너 로그는 넣지 않는다. GitHub 실행 아티팩트 보존은 14일이다. 장기 검산용 자료는 Git에 별도 저장한다.

## 일회용 GitHub Actions

공개 저장소의 표준 Ubuntu 24.04 러너에 한정한다. main의 V20 워크플로는 수동 실행만 허용하고 검증 소스 SHA를 고정한다. 실험 브랜치의 무거운 작업은 전용 표식 파일이 바뀔 때에만 자동으로 실행된다. 다른 저장소에서 실행할 경우 public 조건과 해당 계정의 Actions 사용 정책을 확인한다.

```bash
repo=sokldjs554/five-whys-agent
gh workflow run multi.yml --repo "$repo" --ref main
gh run list --repo "$repo" --workflow multi.yml --limit 3
# 실행 ID를 지정한 뒤
gh run watch "$RUN_ID" --repo "$repo" --exit-status
gh run download "$RUN_ID" --repo "$repo" -D "/tmp/whys-$RUN_ID"
```

| 워크플로 | 조건과 목적 |
|---|---|
| [multi](../../.github/workflows/multi.yml) | 1시간, 장애 6종 각 3회 시도와 HPA, DLQ |
| [steady](../../.github/workflows/steady.yml) | 별도 러너의 V19 무장애 대조 |
| [paired](../../.github/workflows/paired.yml) | V19 이후 네임스페이스를 새로 만들고 V20 측정, 1.5 RPS와 5개 순간 부하 단계 |
| [pacing](../../.github/workflows/pacing.yml) | 100건 동시 제출과 Retry-After 재시도, 도착률 분리 |
| [replicas](../../.github/workflows/replicas.yml) | 준비·생존 탐침 실패, 워커 1·2·4개, HPA 부하와 해소 |
| [maintenance](../../.github/workflows/maintenance.yml) | Primary가 없는 노드에서 앱 5종 drain 후 기존 PVC 확인 |
| [leader](../../.github/workflows/leader.yml) | 실제 Primary를 호스팅한 노드 전체를 3회 중단 |
| [cold](../../.github/workflows/cold.yml) 및 [wide](../../.github/workflows/wide.yml) | CPU와 메모리 제한, 정적 KV와 배치 옵션 비교 |
| [v20-web](../../.github/workflows/v20-web.yml) | SQLite·격리 브라우저 회귀, 운영 접근 없음 |
| [pages-check](../../.github/workflows/pages-check.yml) | 공개 읽기 전용 페이지 캡처, 조사 전송 없음 |

Kind는 Docker·cgroup이 있는 새 호스트에서 전용 `kind-proof` 컨텍스트와 `fw-proof` 네임스페이스를 쓴다. 노드 중단은 이 컨텍스트에서 이름을 확인한 Kind 컨테이너만 대상으로 한다. 별도 클러스터나 운영 네임스페이스로 바꾸지 않는다. [안전 장치](faults.py)는 잔여 디스크 800MiB 미만·가용 메모리 550,000KiB 미만·미완료 18건 이상 또는 실패 8건 이상에서 지속 부하를 중지한다. [순간 부하](spikes.py)는 접수·완료 불일치 또는 오류 5% 초과 시 중지한다. 각 요청 대기와 전체 워크플로에도 시간 상한이 있다.

## 격리 Linux에서 Redis와 Qwen 재현

일회용 Linux 호스트에서 Git 전체 이력, Node 24, Python 3.12, Redis 6.2 이상, taskset, curl, GNU tar가 필요하다. 명령의 시작 위치는 저장소 루트다. 바인딩할 로컬 포트가 비어 있어야 한다. 운영용 환경 변수나 인증 정보를 전달하지 않는다.

```bash
bash experiments/five-whys/prepare.sh
export BASE="$PWD/experiments/five-whys/base"
export QWEN_HOME="$BASE/runner/runtime"
export PY="$PWD/experiments/five-whys/runner-env/bin/python"
export REDIS_BINARY="$(command -v redis-server)"
"$PY" -m pip install redis==6.4.0 aiohttp==3.14.5 psutil==7.2.2 pyyaml
cd scale
npm ci
npm ci --prefix ha
export RUNS="$(mktemp -d)"
"$PY" ha/durability.py > "$RUNS/redis.jsonl"
"$PY" ha/retention.py > "$RUNS/retention.jsonl"
taskset -c 3,4 "$PY" ha/cold.py > "$RUNS/cold.jsonl"
export RUNS="$RUNS/isolated"
CORES=0-2 bash ha/run-local.sh
python3 collect.py "$RUNS/output" "$RUNS"/{single,ha}-{model,infra,constant}
python3 report.py "$RUNS/output"
```

당시 로컬은 Xeon Platinum 8573C, cgroup CPU 4코어 한도, RAM 16GiB, Python 3.12.14, Node 24.22.3, Redis 6.2.14였다. Kind는 Redis 7.4-alpine이다. Qwen2.5-0.5B-Instruct Q4_0과 llama.cpp b7757 체크섬은 [빌드 기록](results/stable/build.txt)에 있다. 독립 프로세스 실험은 디스크·호스트 페이지 캐시를 비우지 않는다. 0.1 CPU 제한은 기동 비용을 분리하기 위한 실험 조건이며 실제 무료 서버의 CPU 보장을 추정한 수치가 아니다.

## 디버깅 실습

- [실패 로그](results/aborted-node/events.jsonl)에서 node-stop 직후 wall·attempts·codes를 찾는다. [워커](consumer.py)의 begin과 [게이트웨이](gateway.mjs)의 commit이 각각 PEL 소유자를 검사하는 이유를 확인한다.
- [복제 검증](durability.py)을 `"$PY" -m pdb ha/durability.py`로 실행하고 `break trial`, `continue`, `p mode`를 사용한다. WAIT 응답과 승격 이후 XRANGE 길이를 대조한다. 0 응답은 복제 확인을 받지 못했다는 의미다.
- [사용자 흐름](browser.mjs)에서 폭 390px일 때 가설을 작성하고 저장 화면을 연다. 첫 모바일 실패는 전역 nav가 실습 버튼을 가렸다. 실습 그룹 스타일을 분리한 뒤 클릭·페이지 전환·재진입까지 확인했다.
