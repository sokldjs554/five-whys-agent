# Redis 장애 전환과 데이터 유실

[실험 코드](durability.py) · [15회 관측 원본](results/durability.jsonl) · [Kind 배치](lab.yaml) · [상태 저장 서비스](broker.sh) · [Sentinel 기동](sentinel.sh)

## 로컬 강제 종료

Redis 6.2.14 프로세스와 시험별 임시 디렉터리를 사용했다. 처음 50건을 기록하고 20건을 읽어 PEL에 남겼다. 그 시점의 RDB를 분리했다. 추가로 10건을 쓰고 10건을 더 읽은 뒤 Primary를 SIGKILL로 종료했다. 단일 구성은 같은 디렉터리에서 새 프로세스를 실행했다. HA는 Sentinel이 다른 노드를 Primary로 광고하고 그 노드에서 master 역할을 읽을 때까지 측정했다. 원래 Primary도 재기동해 복제자로 재합류시키고 두 노드의 XRANGE 해시·건수와 PEL 수를 비교했다.

| 조건별 3회 | 평균 재기동 또는 승격 | 원 Primary 재합류까지 | 승격·재시작 후 매회 발견 | 유실 합계 | 매회 PEL 회수 |
|---|---:|---:|---:|---:|---:|
| 단일, 영속성 없음 | 0.083초 | 해당 없음 | 0/60 | 180 | 0 |
| 단일, AOF everysec | 0.058초 | 해당 없음 | 60/60 | 0 | 30 |
| 복제 2, Sentinel 3, WAIT 1 성공 | 4.286초 | 14.763초 | 60/60 | 0 | 30 |
| 두 복제본 일시 정지, WAIT 0 응답 | 4.270초 | 14.412초 | 60/60 | 0 | 30 |
| 두 복제 링크도 끊음, WAIT 0 응답 | 4.300초 | 14.970초 | 50/60 | 30 | 20 |

- 모두 Primary에서 60건 쓰기 응답을 받았다. 마지막 두 행은 WAIT 1 명령에 **확인한 복제본 수가 0개**로 돌아온 경우다. 마지막 행은 매번 마지막 10건이 사라졌다. 의도적으로 복제 확인을 못 받은 직후 종료한 시험이며, 앱이 확인한 202 응답 30개가 사라졌다는 뜻은 아니다.
- 일시 정지만 한 경우 전송 중이던 데이터가 복제본 재개 후 반영될 수 있다. 연결도 끊은 경우와 달랐다. WAIT를 받아도 디스크 fsync 완료, 다중 노드 동시 손실이나 분할 상황의 선형화 가능성은 보장하지 않는다.
- 분리한 RDB를 매번 독립 프로세스에 복원해 50건과 미처리 20건을 확인했다. 이는 스냅샷 이후 10건을 복구한 결과가 아니다. 살아남은 PEL을 XAUTOCLAIM으로 가져와 각 항목을 두 번 저장 시도하고 SET NX로 한 번만 성공한 뒤 XACK으로 비웠다. Kind 경로는 별도로 PEL 소유자 검증 Lua를 쓴다.
- 재기동과 승격은 다른 동작이다. 숫자만 보고 단일 Redis가 더 안정적이라고 결론 내릴 수 없다. OS 페이지 캐시까지 사라지는 전원 차단이나 물리 디스크 파손을 시험하지 않았다. 초기 Redis 클라이언트의 Sentinel 응답 파싱 오류를 수정해 전체 조건을 재측정했다.

## 다중 노드 유지보수

[실행](https://github.com/sokldjs554/five-whys-agent/actions/runs/49762599619) · [노드 상태](results/drain/nodes.txt) · [배치](results/drain/before.txt) · [시간별 증거](results/drain/events.jsonl) · [이벤트](results/drain/events.txt)

Primary가 없는 워커 노드를 골라 API·에이전트·모델·Redis·Sentinel 전체 앱 라벨에 대해 PDB를 지키며 drain했다. 시스템 Pod는 제외했다. 에이전트가 있는 대상 노드에 5가지 역할이 항상 동시에 배치되는 것은 아니다.

| 회차 | 상태 비저장 역할 재배치 확인 | uncordon 후 동일 PVC와 복제 재확인 | drain 중 별도 Qwen 검증 |
|---|---:|---:|---:|
| 1 | 4.447초 | 12.036초 | 6/6 |
| 2 | 5.417초 | 13.485초 | 6/6 |
| 3 | 5.398초 | 13.247초 | 6/6 |

양쪽 시간은 drain 시작부터 잰 누적 시간이다. 복구 시간에는 중간 질의 배치와 상태 확인 간격이 포함된다. PVC UID 유지, AOF 활성, 기존 복제 링크 정상화를 확인했다. 배경 Qwen 15건이 모두 통과했고 통계 조회 45건 중 실패는 없었다. 의도적으로 실패시킨 작업은 두 번 시도하고 DLQ 1건, 저장 1회였다.

**한계**　로컬 PVC를 쓰는 Redis와 Sentinel은 원 노드가 비활성인 동안 Pending이었다. 다른 노드에서 기존 디스크를 자동으로 넘겨받지 못했다. 이 구간의 FailedScheduling은 실제 관측 결과다. 노드를 영구적으로 잃는 경우에는 복제본 교체·백업 복구 또는 이동 가능한 스토리지와 별도 장애 영역이 필요하다.

## 요청 성공과 복제 복구가 엇갈린 1시간

[실패한 통합 실행](https://github.com/sokldjs554/five-whys-agent/actions/runs/49760920950) · [복제 연결 로그 발췌](results/chained/links.log) · [노드·Pod 변화](results/chained/transitions.txt) · [전체 이벤트](results/chained/events.jsonl)

배경 Qwen 1,801건은 모두 조건을 충족했다. 두 번째 노드 중단 시 broker-1이 Primary였고 broker-2가 승격됐다. 복귀한 broker-1의 IP는 10.244.1.7에서 10.244.1.5로 바뀌었다. 복귀 시 Sentinel 주소 조회가 성공하지 못하면 broker-0을 기본값으로 선택하는 이전 코드 때문에 broker-1이 복제본인 broker-0을 따라갔다. broker-0은 새 Primary의 복제본이었다. 결국 3개가 모두 Running이지만 Primary의 직접 복제본은 1개였다. 장애 후 210초 동안 정상 복제 수를 확인하지 못했다. 노드 중단 2회차가 정상 복구 검사를 통과하지 못했고 다음 8개 실험은 선행 조건을 충족하지 못해 주입되지 않았다. 이 실행에서 완료한 장애 시나리오는 계획한 18개 중 9개다. DLQ와 HPA가 성공해도 이 실행을 성공으로 세지 않았다.

[수정](https://github.com/sokldjs554/five-whys-agent/commit/99064fb)은 빈 디스크를 가진 첫 broker-0에만 최초 구성을 허용한다. 재시작 시 Sentinel 두 곳의 주소가 일치하고 대상의 실제 역할이 master일 때만 복제본으로 합류한다. 장애 후 [검사기](faults.py)가 Primary의 직접 복제본 수와 두 복제본의 상류 주소·링크 상태까지 검증한다. 전체 노드를 한꺼번에 잃어 선출 가능한 Primary가 없는 상태에서는 불확실한 자동 쓰기 재개를 허용하지 않는다. 전체 정전 후 일괄 복원·쿼럼 상실 상태의 운영 복구 절차는 미검증이다.

## 메모리와 소비자 메타데이터

[분리 실험](retention.py) · [Lua](prune.lua) · [원본](results/retention.jsonl)

작업에 설정한 실제 TTL은 7,200초로 1시간 관측 구간보다 길다. 장시간 관측의 메모리 증분에는 아직 유효한 결과 데이터가 포함된다. Redis의 별도 실험에서 유효기간을 20초로 줄이고 3KiB 값 1,000건과 각기 다른 소비자 이름을 만들었다. 키가 전부 만료돼도 소비자 메타데이터가 남았다. Redis 사용량과 프로세스 RSS가 동시에 내려간다고 가정할 수 없다.

- Redis 6.2.14에서 빈 읽기만으로 최근 소비자가 생긴다고 가정한 [첫 검증](results/retention-incomplete.jsonl)은 중도 실패했다. 최근 소비자를 XGROUP CREATECONSUMER로 명시해 조건을 고정했다.
- 3회 모두 idle 10초 이상·pending 0인 1,000개만 배치당 최대 100개씩 정리했다. 최근 소비자와 PEL 보유 소비자는 남았고, 미완료 한 건을 XAUTOCLAIM 후 ACK했다. Redis 사용 메모리는 작업 만료 후 약 1.10MB에서 정리 후 약 0.95MB가 됐다. RSS는 즉시 감소하지 않았다.
- 이 보조 도구는 클러스터·공개 서비스에서 자동 실행하지 않는다. XINFO CONSUMERS는 그룹 전체를 열거하므로 대규모 그룹에서는 Lua의 블로킹 비용을 먼저 평가해야 한다. 전체 애플리케이션의 누수 부재나 실제 운영 TTL 2시간 뒤 정상화를 증명하지 않는다.

## Primary가 있던 노드 전체 중단

전체 워커 노드 중단은 Redis 프로세스 하나를 끄는 실험보다 영향이 크다. 그 노드의 Sentinel, 모델, 에이전트, API도 배치에 따라 함께 내려간다. 다음은 별도의 표적 장애 재현 순서다.

1. [첫 실행](https://github.com/sokldjs554/five-whys-agent/actions/runs/49774039998)에서 노드를 잃어도 다른 노드의 소유 워커가 살아 있으면 1회 처리할 수 있었다. [두 번째 표식 작업](results/leader-first/events.jsonl)은 결과가 저장됐으나 재획득 단언은 실패했다. 이후에는 담당 워커가 다른 노드라면 추가로 강제 종료했으며 extra-owner-loss로 기록했다.
2. [재시험](https://github.com/sokldjs554/five-whys-agent/actions/runs/49775839030)에서는 Primary가 복제본 2개를 인식했지만 [한 링크는 down](results/leader-sync/events.jsonl)이었다. [동기화 로그](results/leader-sync/links.log)로 확인하고 최대 60초간 복제본 자신의 역할·상류·링크까지 기다리도록 수정했다.
3. [연속 교체 실패](https://github.com/sokldjs554/five-whys-agent/actions/runs/49777666147)에서는 재배치로 변경된 IP와 기존 Sentinel 주소 정보가 충돌했다. [Duplicate hostname and port와 복제 실패](results/leader-timeout/links.log), [API 연결 실패와 시간 초과](results/leader-timeout/events.jsonl)를 관측했다. 장애 중 배경 요청 60건 중 42건만 검사 통과했다. 나머지 18건은 접수 확인을 받지 못했고 별도 표식 작업 하나는 접수됐지만 100초 내 결과를 확인하지 못했다. 응답이 없다는 이유로 DB에서 유실됐다고 단정하지 않는다.
4. [최종 수정](https://github.com/sokldjs554/five-whys-agent/commit/e8cb473)은 각 Redis와 Sentinel의 StatefulSet 이름마다 전용 ClusterIP Service를 만들고 해당 주소를 announce한다. 클러스터가 Pod IP를 다시 배정해도 서비스가 유지되는 동안 주소가 유지된다. API는 최초 Redis 연결 중단 시 즉시 종료하지 않고 최대 80초 동안 연결 준비를 기다린다. 이 변경은 일회용 랩에만 적용했다.

[수정 후 실행](https://github.com/sokldjs554/five-whys-agent/actions/runs/49779837351) · [원본](results/leader/events.jsonl) · [서비스 상태 시계열](results/leader/availability.jsonl) · [노드별 배치와 전용 주소](results/leader/before.txt)

| 회차 | 추가 소유 워커 종료 | Primary 승격 관측 | 재획득 결과 확인 | 노드와 복제 정상화 |
|---|---|---:|---:|---:|
| 1 | 없음 | 4.236초 | 33.773초 | 73.463초 |
| 2 | 다른 노드의 워커 1개 | 4.125초 | 18.929초 | 72.425초 |
| 3 | 없음 | 4.867초 | 35.689초 | 69.235초 |

세 회차 모두 새 Primary에서 표식 작업을 찾았고 2회 이상 획득 후 결과가 한 번만 저장됐다. 무작위 부하와 다르게 첫 획득을 지연시킨 표식 작업이다. 초기와 복구 때마다 직접 연결된 복제본 2개와 up을 확인했다. 배경 트래픽 129/129건이 내용·인용 기준을 통과했다. 완료 p95 25.069초, p99 32.070초였다. 통계 조회 131회 중 24회 실패했다. 요청 처리 중 HTTP 5xx가 2회, 통신 실패가 136회 있어 무중단을 의미하지 않는다.

고정 주소 적용 후에도 [앱 전체 drain](https://github.com/sokldjs554/five-whys-agent/actions/runs/49779837412)을 세 번 반복했다. [동일 PVC·복제 재확인](results/drain-stable/events.jsonl)까지 12.322·14.369·13.576초였다. ClusterIP Service를 삭제했다가 다시 만들거나 여러 물리 호스트를 잃었을 때의 내구성은 별도 문제다.
