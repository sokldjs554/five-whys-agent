# Five Whys AI V20 · 검증 결과

[공개 조사](https://five-whys-ai.ykh13571.chatgpt.site/) · [장애 실습](https://five-whys-ai.ykh13571.chatgpt.site/practice) · [익명 참여](https://five-whys-ai.ykh13571.chatgpt.site/participate) · [3분 시연과 재현](REPRODUCE.md) · [제논 요구사항 대조](GENOS.md)

**최종 격리 실험에서 실제 Qwen으로 1시간 동안 1,801건을 완료했다.** 장애·배포 6종을 세 번씩 검증했다. 공개 무료 서버는 유휴 후 평균 50.64초로 15초 목표를 넘겼다. 동시 1,000건의 큐 거절률은 97.6%였다. 운영, 실제 참여자 평가, 합성 부하를 분리해 해석해야 한다.

| 확인할 내용 | 증거 |
|---|---|
| 실제 웹 버전과 운영 데이터 | [화면·배포·측정 정의](DEPLOYMENT.md) · [기존 75건 대조](results/conservation.json) · [과거 참여자 재평가](../../experiments/five-whys/validation/PAIRED.md) |
| 초기 지연 | [원인별 분해와 무료 대안](STARTUP.md) · [서버 시간](results/public.csv) · [CPU 제한 실험](results/quota.csv) |
| 장애와 복제 | [Redis 손실 및 복원](REDIS.md) · [클러스터](lab.yaml) · [Kind](kind.yaml) · [HPA](hpa.yaml) |
| 같은 자원과 도착률 | [처리량·지연 그래프와 해석](LOAD.md) · [최종 실제 추론·무모델 CSV](results/final-pair.csv) · [재시도 비용](results/pacing.csv) |
| 원자료와 자동화 | [검산기](verify.py) · [전체 실행 이력](RUNS.md) · [원본 디렉터리](results/) · [명령어](REPRODUCE.md) |

## 1시간 실험

[V19 무장애 대조](https://github.com/sokldjs554/five-whys-agent/actions/runs/49761410050) · [V20 최종 실행](https://github.com/sokldjs554/five-whys-agent/actions/runs/49781490137) · [전체 수치](results/soak.csv) · [V19 원본](results/control/) · [V20 원본](results/hour/)

두 실험은 별도 GitHub Actions 호스트에서 같은 두 합성 질문을 2초 간격으로 3,600초 동안 보냈다. V20에만 장애를 주입했다. 이 두 실험에서 관측한 차이에는 호스트 차이와 장애 영향이 섞여 있다. 같은 러너에서 정상 부하를 비교한 값은 [별도 표](results/final-pair.csv)에 있다.

| 지표 | V19 대조 | V20 장애 포함 |
|---|---:|---:|
| 배경 요청 접수 / 완료 | 1,801 / 1,801 | 1,801 / 1,801 |
| 완료 TPS | 0.5002 | 0.5002 |
| 평균 / p50 | 327 / 326ms | 638 / 248ms |
| p95 / p99 | 328 / 367ms | 776 / 13,691ms |
| 큐 p95 / 평균 추론 | 1 / 294ms | 1 / 234ms |
| 429 / 중간 5xx 응답 수 | 0 / 0 | 0 / 16 |
| 전송 오류 또는 타임아웃 횟수 | 0 | 95 |
| 완료 결과 미확인 / 중복 저장 관측 | 0 / 0 | 0 / 0 |
| 응답·인용 회귀 검사 통과율 | 100% | 100% |
| 앱 CPU 평균 / 메모리 평균 | 169m / 1,119MiB | 658m / 1,130MiB |
| 초기 5분 → 마지막 5분 메모리 | 1,085 → 1,134MiB | 1,072 → 1,176MiB |
| 통계 조회 실패 / 관측 | 0 / 3,600 | 29 / 3,529 |

**무중단을 입증하지 못했다.** V20에서 배경 작업 6건이 중간 5xx를 받았고 42건이 전송 오류를 경험했다. 같은 요청에서 둘 다 나타날 수 있다. 클라이언트는 같은 ID로 재시도했다. 최장 완료는 40.767초였다. 전송 코드 0에는 시간 초과와 기타 연결 실패가 섞여 있어 분리한 시간 초과율은 알 수 없다. 별도 DLQ 의도 실패나 HPA용 추가 요청은 표의 분모에 넣지 않았다.

![메모리 시계열](results/soak.svg)

V20은 처음과 마지막 5분 평균이 약 103MiB 늘었다. Redis 계층이 약 58MiB를 차지한다. 결과 TTL 2시간보다 짧은 실행이므로 메모리 누수가 없다고 결론 내릴 수 없다. [소비자 잔류와 만료 실험](REDIS.md)에서 작업 만료와 소비자 정리가 별개임을 확인했다.

## 최종 장애·복구 18회

[실행 이벤트](results/hour/events.jsonl) · [회차별 데이터](results/windows.csv) · [조건별 집계](results/impact.csv) · [응답 여부](results/hour/availability.jsonl) · [무결성](results/integrity.csv)

| 실험 | 3회 평균 복구 | 범위 | 전 / 중 / 후 완료 TPS | 통계 응답 실패 |
|---|---:|---:|---|---:|
| Redis Primary 종료·승격·재합류 | 13.23초 | 12.81~13.95초 | 0.53 / 0.48 / 0.51 | 16/38 |
| 에이전트 Pod 강제 삭제 | 11.53초 | 11.34~11.63초 | 0.47 / 0.52 / 0.47 | 0/34 |
| 모델 Pod 강제 삭제 | 5.04초 | 4.48~5.69초 | 0.53 / 0.33 / 0.53 | 0/15 |
| 워커 노드 중단·재시작 | 69.47초 | 68.05~72.15초 | 0.47 / 0.50 / 0.53 | 13/139 |
| 에이전트 drain·재배치 | 5.93초 | 5.32~6.35초 | 0.53 / 0.45 / 0.49 | 0/17 |
| Rolling Update와 Rollback 합계 | 16.77초 | 15.83~17.50초 | 0.47 / 0.50 / 0.51 | 0/50 |

- 시간은 주입 시작부터 실험별 사후 조건과 여유 복제본을 확인하기까지다. 노드 시험은 의도적으로 NotReady까지 기다리고 노드를 다시 시작했다. 노드 복구 69초가 서비스 중단 69초를 뜻하지 않는다. 성공한 통계 응답 사이 최대 간격은 노드 중단 구간 22.019초, Redis 장애 구간 8.236초였다. 이는 검사 주기·응답 지연을 포함하는 관측 공백이다.
- 각 회차 전후 15초와 장애 구간에서 발행한 배경 요청은 각각 135/135, 182/182, 138/138이 응답·인용 조건을 충족했다. 짧은 구간의 TPS는 표본 수가 작고 구간을 넘어 완료될 수 있다. Redis 자체 승격은 5.471·6.384·5.726초였다. Primary·워커·노드 종료 시 처리 중인 표식 작업 9건이 재획득됐고, 각 결과는 한 번 저장됐다. 재할당을 포함해 그룹 소유권을 확인하고 중복 저장을 차단했다. 외부 부수 효과까지 정확히 한 번이라는 보장은 없다.
- 워커 업데이트는 환경 변수 변경으로 새 ReplicaSet을 만든 후 실제 질의로 동작을 확인하고 undo 후 다시 질의했다. 데이터 스키마 롤백은 하지 않았다. HPA는 최고 4개에서 2개로 되돌아왔고 부하 해소 후 확인까지 96.594초였다. 실패 주입 작업은 시도 2회 후 DLQ에 기록했다. 통합 실행의 drain은 워커 라벨 대상이다. [앱 전체 drain과 Primary 노드 직접 종료](REDIS.md)는 별도 실행이다.

### 실제 배치 확인

[4개 노드](results/hour/nodes.txt) · [초기 Pod·Service·PVC](results/hour/before.txt) · [Pod 전이](results/hour/transitions.txt) · [노드 전이](results/hour/node-changes.txt) · [최종 상태](results/hour/final.txt) · [워커별 처리량](results/workers.csv) · [리소스 표본](results/hour/resources.jsonl)

Kubernetes v1.37.0, 컨트롤 플레인 1개와 워커 노드 3개다. 초기 worker-57c66b8fbf-dpnfn은 proof-worker3에서 실행됐고 모델은 proof-worker와 proof-worker2에만 있었다. 이 워커의 실제 Qwen 응답은 노드 간 호출을 포함한다. 반대로 proof-worker2의 worker-57c66b8fbf-rfq6b는 해당 노드에 API가 없어 원격 Pod로 완료를 제출했다. 모든 Kind 노드는 같은 물리 호스트를 공유한다. 이 결과로 물리 서버·리전 간 고가용성이나 실제 외부 사용자 수를 주장할 수 없다.

### 실패 기록

- [첫 안전 중단](results/aborted-node/)은 모델과 API의 장애 노드 주소가 라우팅에 남아 대기가 누적됐다. Headless Service의 다른 주소로 연결 전환을 추가했다.
- [복제 단계가 꼬인 실행](results/chained/)은 1시간 배경 요청을 완료했지만 18개 시나리오 중 9개만 복구 판정을 통과했다. [최초 수정 후 실행](results/hour-race/)은 18개를 모두 통과했다.
- [그 다음 반복](results/hour-sync/)은 배경 1,801건 통과와 별개로 두 번째 Redis 승격이 30.601초 걸렸다. 표식 작업 한 건은 3번째 획득 때 실패 결과가 남아 17/18로 끝났다. 최종 실행에서 통과했더라도 임대보다 긴 전환 지연은 여전히 위험하다.
- [연속 Primary 노드 교체 중 Sentinel 충돌](results/leader-timeout/links.log)이 관측돼 인스턴스마다 고정 Service IP를 사용했다. 최종 통합 시험의 [소스 커밋](https://github.com/sokldjs554/five-whys-agent/tree/9637655d08ff791b54af409864c6ad28277a2b9c/scale/ha)과 결과 정리 커밋은 별도다.
