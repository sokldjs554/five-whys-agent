# 실행과 검산

[요약](README.md) · [실험 조건](PLAN.md) · [구성 선택](ARCHITECTURE.md)

## 3분 시연

1. 첫 30초에 [공개 서비스](https://five-whys-ai.ykh13571.chatgpt.site/)에서 “주문 연동부가 상류 서버의 응답을 기다리다 끊긴 건 어느 배포와 관련 있어? (개발자 테스트)”를 제출한다. 괄호까지 넣어 실제 외부 평가와 분리한다. 무료 워커가 잠들어 있으면 1분 이상 걸릴 수 있다.
2. 기다리는 동안 [Pod 전환](results/kind2/transitions.txt), [복구 시간](results/recovery.csv), [1·2·4개 확장](results/kind.csv)을 확인한다. 첫 번째 링크의 `0/1` → `1/1`과 세 번째 링크의 동일 모델 수 조건을 비교한다.
3. 결과의 배포·로그 인용을 열어 504와 SQL 단서를 대조한다. 이어서 “추천 모델이 느려진 원인은? (개발자 테스트)”에서 주문 SQL을 원인으로 제시하는지 확인한다. 공개 서버가 늦으면 [실제로 저장한 점검 결과](results/live.json)와 [격리 실험의 요청별 근거](results/kind2/events.jsonl)를 구분해 확인한다.
4. 3분이 되기 전에 [실험별 측정표](results/lab/summary.csv)의 offered, done, limited, calls를 대조한다. 외부 사용자 평가가 목적일 때만 [참여 안내](https://five-whys-ai.ykh13571.chatgpt.site/participate)를 사용한다.

## GitHub Actions

- 공개 저장소의 Actions에서 [Five Whys Kind verification](https://github.com/sokldjs554/five-whys-agent/actions/workflows/genos-kind.yml) 또는 [Five Whys field dashboard](https://github.com/sokldjs554/five-whys-agent/actions/workflows/genos-web.yml)를 고른다. 쓰기 권한이 있으면 Run workflow에서 main을 선택한다. 해당 커밋과 이력이 있는 공개 포크에서도 재현할 수 있다. 비공개 저장소에서는 작업을 건너뛴다.
- main의 수동 워크플로는 Kind를 `88e876d3ab8bd78f3dff394c73b0f29be7cbaac6`, 웹을 `0ffa8d9c167a04fd6a7bb39aff02672586ff7bce`에 고정한다. 이 디렉터리를 포함하는 검증 브랜치에서 Kind가 push에 반응하는 유일한 경로는 `scale/cluster/RUN_KIND`다. 일반 변경에는 대형 시험이 돌지 않는다.
- ubuntu-24.04 표준 러너와 읽기 전용 저장소 권한을 쓴다. 28분 상한, 임시 네임스페이스, 임의 생성한 Secret, 공개 이미지와 해시를 대조한 모델만 필요하다. 실행 후 14일간 보관되는 kind-evidence 또는 isolated-ui를 받는다. [별도 보존 파일](results/)에는 비밀값과 CI의 서명 URL을 넣지 않는다.

```bash
gh workflow run genos-kind.yml --repo sokldjs554/five-whys-agent --ref main
gh run list --repo sokldjs554/five-whys-agent --workflow genos-kind.yml --limit 3
# 실행 번호를 확인한 뒤 RUN_ID에 지정
gh run view "$RUN_ID" --repo sokldjs554/five-whys-agent --log
gh run download "$RUN_ID" --repo sokldjs554/five-whys-agent -n kind-evidence -D proof
```

## 모델 다운로드 없이 검산

Linux 또는 macOS, Python 3.10 이상. 저장소의 고정된 CSV를 읽어 성공 응답의 전체 순위로 p95를 다시 계산한다. CPU, 저장 횟수, 큐 길이는 벤치마크가 기록한 관측치다. 검산 스크립트는 원문 답변을 채점하지 않는다.

```bash
git clone --branch codex/genos-kind https://github.com/sokldjs554/five-whys-agent.git
cd five-whys-agent/scale
python3 report.py results/lab
python3 kind_report.py
python3 notification.py
python3 charts.py
git diff --exit-code -- results
```

## 별도 Linux 호스트에서 실험 재현

운영 DB와 네트워크 자격 증명이 없는 일회용 환경에서 실행한다. 가용 CPU 번호는 `taskset -pc $$`로 확인한다. 아래 예시는 0–4가 보이는 환경이다. 호스트 Redis 인스턴스를 연결하지 않는다. 매번 임시 비밀번호와 비어 있는 loopback 포트로 redis-server를 직접 시작한다. 로컬 Redis 6.2 이상, Git 전체 이력, Node 24, Python 3.12, curl, tar, npm이 필요하다. 모델 준비 스크립트는 체크섬을 검증한다.

```bash
# 저장소 최상위에서 실행
bash experiments/five-whys/prepare.sh
export BASE="$PWD/experiments/five-whys/base"
export QWEN_HOME="$BASE/runner/runtime"
export PY="$PWD/experiments/five-whys/runner-env/bin/python"
export REDIS_BINARY="$(command -v redis-server)"
"$PY" -m pip install redis==6.4.0 aiohttp==3.14.5 psutil==7.2.2
cd scale
npm ci
export RUNS="$PWD/runs/$(date -u +%Y%m%d-%H%M%S)"
mkdir -p "$RUNS"
bash run.sh smoke
"$PY" integrity.py "$RUNS/integrity"
for phase in infra control matrix model mix rates steady quota finalist soak
do
  bash run.sh "$phase" || break
done
"$PY" collect.py "$RUNS/csv" "$RUNS"/{infra,control,matrix,model,mix,rates,steady,quota,finalist,soak}
"$PY" report.py "$RUNS/csv"
```

기본 CPU는 0–2, soak는 3,4를 사용한다. 재현 시 번호가 다르면 run.sh의 할당을 먼저 맞춘다. 원 실험은 4 CPU의 공통 할당량을 두 CPU 집합이 공유했다. 일부 시험이 시간상 겹쳤으므로 순차 재현에서도 수치가 달라질 수 있다. 파일 경로를 재사용하면 드라이버가 중단된다. 개별 실험은 예를 들어 `"$PY" bench.py "$RUNS/check4" matrix stream-4-8-1-1`로 실행한다. 인자는 방식, 워커, 총 슬롯, 서버, 연속 배칭 여부 순서다.

## 문제를 직접 추적하는 방법

- `requests.csv`에서 특정 run을 골라 t, code, queue, model, ms를 확인한다. 429는 완료 지연에서 빠지므로 전체 완료율과 함께 해석한다. 모델 호출은 최초 응답으로 끝난 논리 작업의 calls 값이며 실패한 시도의 서버 연산량은 포함하지 않는다.
- Kind events.jsonl에서 reclaimed와 model-retry를 찾는다. attempts와 commits를 분리하고, 같은 시각의 Pod 교체와 대조한다. worker.log의 ListToolsRequest와 모델 서버 로그의 POST 요청은 CI 아티팩트에서 확인할 수 있다.
- HPA가 움직이지 않으면 먼저 metrics-server의 초기 수집 지연, `kubectl top pods -n fw-proof`, `kubectl describe hpa worker -n fw-proof`를 확인한다. CPU 요청값을 낮춘 데모다. 이 클러스터에 한해 kubelet 인증서 검증을 완화했다. 운영 환경에 이 설정을 복사하지 않는다.
- 로컬 Kind는 다른 클러스터 자격 증명이 없는 새 Docker 환경에서만 시도한다. `kind create cluster --name proof --wait 120s` 이후 scale에서 `mkdir -p proof && bash cluster/build.sh && bash cluster/run.sh`를 실행한다. 스크립트가 실행 중인 Pod를 삭제하고 모델을 중단하므로 컨텍스트 이름을 검사한다. 이 저장소에서 검증한 실행 환경은 GitHub 호스팅 러너다.
- 격리된 웹 회귀 검사는 Linux에서 `INSTALL_BROWSER=1 bash scale/web-test.sh`로 실행한다. Playwright가 의존성을 설치하며, 실제 참여 링크와 운영 계정에 요청을 보내지 않는다. [공개 서비스 상태 검사](observe.py)는 별개다. 질문을 만들지 않고 분당 읽기 한 번만 수행한다.
