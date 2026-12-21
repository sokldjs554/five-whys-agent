# 배포 경계와 기술 선택

[공개 V19](https://five-whys-ai.ykh13571.chatgpt.site/) · [서비스 검증](FIELD.md) · [측정값](README.md) · [실행 방법](REPRODUCE.md)

## 공개 서비스

```mermaid
flowchart LR
  B["브라우저 · 익명 쿠키"] --> UI["Next.js 정적 웹"]
  UI --> API["Sites HTTP API · V19"]
  API --> DB[("DB · jobs / feedback / recheck")]
  API --> F[("동의 기간 · 일별 ID · 워커 관측")]
  R["무료 Render · Python"] -->|claim / complete| API
  API -->|유휴 시 시작 요청| R
  R --> M["llama.cpp · Qwen 0.5B"]
  R --> MCP["MCP · 로그 / 배포 / 보고서"]
  O["관리자"] -->|소유자 확인| API
```

V18의 비동기 작업 테이블과 제한, 검색과 근거 검증, 재평가 버전, 개인별 기록·휴지통은 유지했다. V19는 모집 동의와 집계를 추가했다. 모델 서버의 시작 시간과 메모리에 여유가 적어 공개 무료 플랜에 Redis와 여러 모델을 추가하지 않았다. [기존 구조와 측정](../experiments/five-whys/submission/README.md).

## 별도 실험

```mermaid
flowchart LR
  D["loopback 드라이버 / Kind 포트 포워딩"] --> A["Node API · 고정 합성 질문"]
  A -->|접수 Lua| R[("Redis · 작업·제한·캐시")]
  R -->|XREADGROUP / XAUTOCLAIM| W["Python 워커 1–8"]
  W --> C["MCP · 주문 예제 데이터"]
  W --> S["모델 라우팅"]
  S --> M1["Qwen 1"]
  S --> M2["Qwen 2"]
  W -->|결과| A
  A -->|소유자 대조 · 단일 기록 · XACK| R
  A -->|재시도 소진| F["dead 스트림"]
  H["Kind · Metrics Server + HPA"] -->|CPU, 1–4 Pods| W
```

- [gateway.mjs](gateway.mjs)는 네 가지 합성 입력만 받는다. V18 정책과 검증기를 가져오고 입력별 조사 계획을 미리 계산한다. 사전 처리와 세션 비용을 포함한 V18 전체 웹과 API 비용이 다르다. 동일한 Python 조사 코드·모델 파일을 사용해도 차이 전체를 Redis 효과로 해석할 수 없다.
- [consumer.py](consumer.py)는 서버와 MCP 세션을 재사용한다. 모델이 도구 호출을 위한 짧은 계획을 내고 Python이 검색과 검증을 수행한다. 결과는 검증된 자료와 정형 설명을 결합한다. 토큰 수는 실제 completion_tokens다. 장문 생성이나 범용 챗봇 처리량으로 일반화하지 않는다.
- 클라이언트 식별자를 키로 분리한 900초 캐시, 60초 이동 구간과 진행 중인 작업 수를 함께 검사한다. 로컬 모델은 전역 120건/분·진행 24개, 인프라는 3,000건/분·256개다. Kind는 짧은 확장 시험을 위해 240건/분이다. 브라우저당 6건/분과 동일 제한 대조군 25건/분·12개를 둔다. 혼합 실험의 즉시 응답도 분당 quota를 소비한다. 큐가 가득 차면 2초, 속도 제한은 보수적으로 60초 후 재시도하도록 응답한다. 실험마다 사용한 서로 다른 익명 클라이언트는 가상 입력이다.
- 같은 ID는 기존 작업을 참조하고 소유자나 질문이 달라지면 409를 반환한다. Redis PEL의 현재 소유자와 stream ID를 대조하고 저장·ACK·정리를 Lua로 실행한다. 소유권이 바뀌면 이전 실행이 결과를 덮어쓸 수 없다. [경쟁 테스트](results/integrity.json)에서 20회 동시 제출 중 한 번만 접수했고, 강제 인계 후 이전 워커의 쓰기는 409, 새 워커의 저장은 1회, 뒤늦은 완료는 0회였다.
- 로컬 12초, Kind 15초 뒤 미완료 메시지를 회수한다. 추론은 최대 두 번 시도한다. 실패를 저장하고 dead에 남긴다. [실험](cluster/verify.py)은 워커가 가져간 직후 대기 지점을 넣고 Pod를 지운다. 모델 실험은 서버를 0개로 만든 뒤 요청하고 첫 실패 뒤 1개로 복구한다. 두 경우 모두 결과 저장은 한 번이어야 한다. 작업 재실행 자체는 일어날 수 있다.
- 임시 Redis는 복제와 내구성 검증 대상에서 제외했다. 결과 TTL은 2시간이며 브로커가 손실되면 작업과 캐시도 사라진다. 장기 운영에 필요한 보존·만료, DLQ 재처리 승인, 메시지 유실 대책은 별도로 검증해야 한다. 실험의 공용 Secret 및 클라이언트 표기는 외부 사용자 인증에 사용할 수 없다.

## 기존 Redis 알림이 느렸던 이유

[공개된 이전 결과를 다시 집계](notification.py)한 [36건씩의 비교](results/notification.csv)에서 pulse 평균은 폴링 3,332ms, 알림 4,504ms였다. 접수 23.74 → 46.89ms, 큐 2,325.83 → 3,162.78ms, 추론 949.26 → 1,272.40ms였다. 알림에서 claim까지는 평균 6.24ms였다. 요청별 소켓으로 RPUSH와 BLPOP을 처리한 뒤 기존 HTTP claim과 DB 조정을 다시 거치는 경로였고, 추론 슬롯은 그대로였다. 접수 비용과 큐·모델의 변동이 함께 관측됐다. 알림 지연만으로 전체 차이를 설명할 수 없으며 각 변화의 인과 기여도를 분리한 실험은 없다.

Streams 실험에서는 브로커가 직접 작업을 분배한다. 재전달과 결과 저장 제어에는 이점이 있었지만 동일 제한에서 모델 처리량이 항상 늘지 않았다. 급증 시 거절보다 긴 대기가 더 나쁜 상황도 있어 V19의 공개 제한을 바꾸지 않았다.

## Kubernetes 실행 환경 결정

| 방법 | 확인한 범위와 결정 |
|---|---|
| 기존 K3s | [노드 등록 후 sandbox 실패](../experiments/five-whys/submission/kube/README.md). cgroup 쓰기 권한이 원인이었다. |
| 현재 컨테이너의 Docker, Minikube, k3d, Kind | 로컬 Docker 29.9.2 데몬 조회는 성공했다. cgroup v2 드라이버는 none이고 현재 컨테이너의 cgroup 마운트는 읽기 전용이며 /dev/kvm은 없다. 중첩 클러스터의 리소스 격리를 보장하기 어려워 Docker 드라이버 방식은 호스팅 러너에서 실행했다. Minikube의 호스트 직접 설치나 권한 변경은 선택하지 않았다. |
| GitHub 호스팅 Ubuntu + Kind | [준비 실행](https://github.com/sokldjs554/five-whys-agent/actions/runs/49459692766)에서 런타임을 확인했다. 실제 워크로드를 여러 번 실행하고 메트릭·복구·롤백을 검증했다. |
| GitHub에서 k3d·K3s, 별도 무료 클러스터 | 같은 Linux 러너에서 배포할 수 있는 대안이다. Kind가 목표를 충족해 별도 제공자의 가입, 카드 등록, 호스트 서비스 변경이나 동일한 시험의 다른 배포판 반복을 진행하지 않았다. 실제 실행 근거는 Kind에만 있다. |

[배포 파일](cluster/lab.yaml)은 ConfigMap, Deployment, Service와 리소스 요청 및 제한을 포함한다. Secret은 [클러스터 시작 시](cluster/run.sh) 무작위로 생성하며 Git에 저장하지 않는다. 컨테이너의 started·ready, cgroup v2 실측, Service endpoint 이탈과 복귀, liveness 재시작을 확인한다. Redis의 단순 장애 복구와 처리 중인 워커의 장애 복구를 혼동하지 않는다.

CPU 요청 20m, 목표 75%, 45초 축소 안정화 창은 짧은 시연에 맞춘 값이다. HPA는 실제 Metrics Server 신호를 사용한다. 워커 Service가 비정상 Pod를 제외해도 Redis 소비자는 별도의 프로세스이므로 Service 제거 자체로 작업 소비가 차단되지는 않는다. 업데이트는 워커 환경 변수로 새 ReplicaSet을 만들고 undo 후 환경 변수 제거와 새 조사 성공을 대조한다. 이미지 교체 중 무중단 SLO, 다중 노드 장애, GPU 확장은 검증되지 않았다.
