# 일회용 Kind 클러스터에서 실행한 Qwen 조사

[기본 브랜치의 성공 실행](https://github.com/sokldjs554/five-whys-agent/actions/runs/49464897140) · [워크플로](https://github.com/sokldjs554/five-whys-agent/blob/main/.github/workflows/genos-kind.yml) · [검증 코드](cluster/verify.py) · [실행 방법](REPRODUCE.md)

## 실행별 증거

| 실행 | 검증 범위 | Qwen 결과 | 장애 후 결과 복구 | HPA |
|---|---|---:|---|---|
| [1](https://github.com/sokldjs554/five-whys-agent/actions/runs/49460583437) · [기록](results/kind1/) | 기본 실행, 워커 교체, 확장, 배포와 롤백 | 219 | 워커 15.963초 | 1 → 4 → 1 |
| [2](https://github.com/sokldjs554/five-whys-agent/actions/runs/49461837893) · [기록](results/kind2/) | 모델 서비스 중단과 복제, DLQ 추가 | 295 | 워커 15.965초, 모델 15.760초 | 1 → 3 → 1 |
| [3](https://github.com/sokldjs554/five-whys-agent/actions/runs/49463292989) · [기록](results/kind3/) | 캐시 범위와 충돌하는 재시도 검사 추가 | 267 | 워커 16.311초, 모델 16.508초 | 1 → 4 → 1 |
| [중단](https://github.com/sokldjs554/five-whys-agent/actions/runs/49464112736) · [기록](results/failed-kind/) | readiness 장애 해제 실패로 이후 단계 미실시 | 별도 | 측정 전 중단 | 미실시 |
| [4](https://github.com/sokldjs554/five-whys-agent/actions/runs/49464897140) · [기록](results/kind4/) | 동일 Pod에 장애 주입·해제, main 수동 실행 | 279 | 워커 16.066초, 모델 15.961초 | 1 → 3 → 1 |

성공한 4회에서 요청 ID 기준 결과 1,060건을 재검산했다. 워밍업, HPA 구동, 복구 후 확인도 포함한다. 각 결과는 모델 1회 성공, 생성 토큰 양수, 캐시 미사용, 시나리오 근거 규칙 통과와 단일 저장을 확인했다. 의도적으로 만든 DLQ, 실패한 서버 접속, 캐시 적중은 Qwen 성공 결과 건수에서 제외한다. [복구 표](results/recovery.csv)와 [사용한 검산 코드](kind_report.py).

## 최종 수동 실행에서 무엇을 확인했나

1. [컨테이너 빌드](cluster/Dockerfile)에서 Node API, Python 워커, 모델 서버를 독립 빌드했다. [이미지와 모델 체크섬](results/kind4/build.txt), [Kubernetes 버전](results/kind4/nodes.txt), [실제 Service와 엔드포인트](results/kind4/services.txt).
2. [Pod 상태 전환](results/kind4/transitions.txt)에서 시작과 Ready를 확인했다. [이벤트](results/kind4/events.txt)에는 시작 직후의 프로브 실패, 고의로 유도한 readiness와 liveness 실패가 남아 있다. [실행 로그](results/kind4/events.jsonl)의 pods는 요청·제한과 시작·준비 상태를, cgroup은 프로세스 안에서 읽은 상한을 담는다. 테스트 키 없는 요청은 403이었다.
3. 클라이언트는 API Service에 포트 포워딩으로 접근했다. 워커는 클러스터 DNS를 통해 Redis에서 작업을 읽고 MCP 도구와 모델 Service를 호출한 뒤 API로 결과를 썼다. 모델 두 Pod의 컨테이너 로그에서 성공 POST를 각각 18회와 27회 확인했다. Pod별 **누적** 수치로 두 서버 측정 구간만의 분포와 다르다. ClusterIP가 두 Pod에 전달했음을 확인하는 용도다.
4. 워커 readiness를 내리니 Service endpoint가 0개가 됐다. 복귀 후 liveness 실패를 유도해 컨테이너 재시작까지 14.410초를 관측했다. 워커가 작업을 가져간 직후 Pod를 지웠고 교체 Pod는 4.255초 뒤 준비됐다. 다시 전달된 결과는 16.066초 뒤 완료됐다. 모델 서버를 0개로 축소한 후 요청하고 1개로 복구했을 때 준비에는 3.390초, 요청 시점부터 결과까지 15.961초가 걸렸다. 두 작업은 각각 시도 2회와 저장 1회를 기록했다.
5. 워커의 환경 변수를 변경해 롤링 업데이트하고 새 Pod에서 조사했다. rollout undo 후 새 Pod의 환경 변수 제거와 보고서 비교 성공을 확인했다. HPA의 실제 CPU 지표를 기다린 뒤 요청을 발생시켰다. 부하가 줄고 80.856초 후 1개로 돌아왔다. [최종 리소스](results/kind4/final.txt).
6. 정상 큐를 비우고 고의 실패 메시지를 두 번 제출했다. 재제출은 기존 작업을 반환했다. 총 두 번 시도한 뒤 실패 결과 하나와 DLQ 항목 하나가 남았다. 정상 요청의 유실이 아니다.

## 워커와 모델 서버 수

![Kind 처리량](results/kind.svg)

[회차별 TPS와 p95](results/kind.csv) · [워커별 처리량](results/kind-workers.csv)

각 구성에서 12건씩 3회, 클라이언트 동시성 최대 8이다. 모델 하나는 2슬롯이다. 같은 모델 한 대에서 1·2·4워커의 완료 처리량은 4개 클러스터에서 각각 약 2.33·4.48·3.31 TPS였다. 두 모델을 둔 세 실행에서 4워커는 7.43·3.58·5.10 TPS였다. 두 모델을 둘 때 슬롯과 CPU·메모리 허용량도 늘어나므로 고정 자원에서 복제가 속도를 얼마나 높였는지 이 표만으로 추정하지 않는다. 최종 실행에서는 모델 하나와 워커 둘이 모델 둘과 워커 넷보다 빨랐다. 고정 비용 기준의 첫 후보는 워커 둘과 모델 하나다.

Kubernetes는 워커 소실과 자원 변경 복구에 효과가 있었다. CPU를 기준으로 워커만 늘리면 모델이 병목일 때 처리량이 오히려 낮아질 수 있다. 운영 도입 전 큐 체류 시간과 모델의 유휴 슬롯으로 확장 조건을 다시 검토해야 한다.
