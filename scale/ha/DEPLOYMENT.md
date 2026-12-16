# 공개 서비스와 실험 환경

## 공개 V20

[조사](https://five-whys-ai.ykh13571.chatgpt.site/) · [실습](https://five-whys-ai.ykh13571.chatgpt.site/practice) · [익명 평가 안내](https://five-whys-ai.ykh13571.chatgpt.site/participate) · [저장된 조사 한 건](https://five-whys-ai.ykh13571.chatgpt.site/#examples/qwen-after-reply-0)

```mermaid
flowchart LR
  U[브라우저] --> W[Next.js 정적 화면과 Sites API]
  W -->|접수 · 결과 · 피드백| D[(운영 DB)]
  W -->|실제 조사 시 깨우기| R[Render 무료 워커]
  R -->|리스 · 진행 · 완료| W
  R -->|한 프로세스와 두 슬롯| Q[Qwen 0.5B Q4_0]
  R -->|요청별 세션| M[MCP 서버와 읽기 전용 인덱스]
  M --> E[예제 로그 · 배포 · 보고서]
  W -->|소유자 인증| S[관리 통계]
```

Sites 버전 20의 소스 커밋은 `8832f1093527312191caff71a44221131f2987e6`이다. 공개 UI와 API 변경분은 [ee443d8](https://github.com/sokldjs554/five-whys-agent/tree/ee443d8/scale/ha/site)에 있다. 실제 배포본에서 첫 화면·실습·참여 화면의 HTML SHA-256이 로컬 빌드와 각각 일치했다. 세션과 가용성 API의 릴리스는 V20, 미인증 관리 API는 401, 예제 세 건은 200이었다. [390px·1440px 공개 화면 검사](https://github.com/sokldjs554/five-whys-agent/actions/runs/49762967916)는 외부 요청을 같은 사이트의 허용한 GET으로 제한한다.

Render 배포 당시 main은 `0878b72cb2006f10019d943e67a047f08ca06553`이었다. 빌드는 원본 조사 코드의 해시를 확인하고 별도로 어댑터를 적용한다. [V20 워커 변경](https://github.com/sokldjs554/five-whys-agent/commit/530a1a5)과 [원본 워커](../../experiments/five-whys/base/runner)의 조합이다. 배포한 어댑터 tar.gz SHA-256은 `9af13bed027a3787ef9d828b88ad616f976a5130e45ec2417924181d0b56b233`이다. 이전 어댑터는 `01cbb248ed1186555ba9f1d903d46c71ca57790013641cd9113f1bd2041af200`이다. 문서와 워크플로 갱신은 워커 재배포를 트리거하지 않는다. GitHub·Sites·Render의 커밋은 서로 다르다.

- Render의 시작 신호를 받으면 HTTP를 먼저 열고 모델을 초기화한다. 질문 범위 판정에 필요한 Python 모듈 로딩과 겹친다. 모델 락과 요청별 MCP 세션을 유지한다. 같은 증거 인덱스와 정적 메뉴 KV를 재사용한다. 기존 인용 검증·범위 밖 질문 보류·서비스별 상한을 그대로 사용한다.
- 프런트엔드는 동시 전송을 막고 동일 요청 ID를 재사용한다. 워커의 최근 응답과 실제 모델 준비 단계는 구분한다. 조사 중 페이지를 닫아도 같은 브라우저의 조사 기록에서 다시 열 수 있다. 쿠키 삭제·시크릿 모드 종료·다른 기기에서는 이어지지 않을 수 있다.
- [실습](site/ui/app/practice/page.tsx)은 504 원인 가설, 서로 다른 DB 부하의 선후관계, 충돌하는 배포 기록을 다룬다. 가설을 제출하면 고정된 해설·저장된 결과·원문 자료를 보고 스스로 대조한다. 가설을 서버에 보내거나 모델로 자동 채점하지 않는다. 로컬에 완료한 사례 번호만 남긴다. 공개 예제와 캐시 응답은 실시간 Qwen 호출에 더하지 않는다.
- [필드 SQL](site/worker/field.mjs)과 [관리 화면](site/ui/app/FieldStats.tsx)은 일반 사용, 익명 평가, 실제 동시 실험, 재평가, 개발·운영 점검, 자동화·부하를 분리한다. 익명 브라우저 ID는 고유 인원과 다르다. 기존 식별자와 동시 실험을 재분류하지 않았다. [원래 평가 10쌍](../../experiments/five-whys/validation/PAIRED.md)의 3.1→4.3은 과거 평가이며 V20 만족도는 아직 측정하지 않았다.
- DAU와 WAU는 KST 오늘 및 오늘 포함 7일간 활성 ID 수다. 신규·재방문은 경로별 최초 관측일 기준이다. 시간대별 요청과 최대 시도량에는 분류된 HTTP 오류도 포함한다. 서버의 처리 구간이 겹치는 작업 수와 1분 동안 질문 제출·결과 열람이 있었던 브라우저 수를 따로 센다. 탭을 켜 둔 인원, 초 단위 연결 수는 측정하지 않는다.
- [추가 테이블](site/drizzle/0009_engagement.sql)은 V20 요청의 재시도 표식과 소유 브라우저가 결과를 처음 열었다고 알린 시각을 기록한다. 중복 전송 시 첫 열람 시각을 덮어쓰지 않는다. 재시도율은 자동 재전송 또는 재획득이 있었던 접수 건 비율이다. 10분 지난 완료 건 중 10분 이내에 열람 신호가 없던 비율은 이탈 추정치다. 통신 오류와 브라우저 차단도 포함한다. 완료율에는 정상 보류를 포함한다. 가용성은 관측 분과 하트비트·장애 이력 기반이다. 유휴 상태가 허용되는 서비스에서 외부 가동률이나 SLA를 보장하지 않는다.
- [합성 관리자 화면](results/ui/panel-1440.png)은 인메모리 SQLite와 가상 소유자만 사용했다. 새로운 사용자 등록·연락·홍보는 하지 않았다. 관리 화면의 익명 코드는 개인별로 외부에 공유하지 않는다.

| 실제 공개 화면 | 모바일 | 데스크톱 |
|---|---|---|
| 첫 화면 | [390](results/live/home-390.png) | [1440](results/live/home-1440.png) |
| 참여 방법 | [390](results/live/intro-390.png) | [1440](results/live/intro-1440.png) |
| 가설 비교 | [390](results/live/practice-390.png) | [1440](results/live/practice-1440.png) |
| 저장된 조사 | [390](results/live/record-390.png) | [1440](results/live/record-1440.png) |

## 격리된 V19 → V20

```mermaid
flowchart TB
  L[러너 내부 부하 발생기] --> S[NodePort 30090]
  S --> A[API 2개]
  A -->|V19 실험 대조군| X[(단일 Redis)]
  A -->|V20 실험| P[(Redis Primary)]
  P -->|비동기| R1[(Replica)]
  P -->|비동기| R2[(Replica)]
  T[Sentinel 3개 · 정족수 2] -. 감시와 승격 .-> P
  T -. 주소 조회 .-> A
  T -. 주소 조회 .-> W
  P -->|Streams · agents 그룹| W[Python 워커 2개]
  W -->|MCP · 인용 검증| E[고정 합성 자료]
  W -->|headless 서비스| Q[llama.cpp 2개 × 2슬롯]
  W -->|결과와 소유권 확인| A
  H[Metrics Server · HPA] -->|별도 구간 2~4개| W
```

Kind 컨트롤 플레인 1개와 워커 노드 3개는 **단일 Ubuntu 호스트**의 컨테이너다. 비교용 V19도 동일한 다중 노드 토폴로지에서 실행한다. 공개 서비스에는 이 부하나 장애를 보내지 않는다.

- [생성기](generate.py)와 [실행 매니페스트](lab.yaml)는 노드 호스트명을 사용한다. Redis와 Sentinel은 각각 required anti-affinity와 개별 PVC를 쓰는 StatefulSet이다. Redis와 Sentinel은 인스턴스별로 별도의 ClusterIP Service를 사용해 노드 복귀 후에도 같은 주소로 발견된다. API·워커·모델은 preferred anti-affinity와 spread를 쓴다. 비교 실험의 분산 조건은 양쪽 모두 DoNotSchedule로 통일했다. PDB는 각 상태 저장 역할 2개, 그 외 1개 이상 가용 조건이다. 강제 종료나 물리 장애를 PDB가 막아 주지는 않는다.
- 비밀값은 러너에서 생성한 일회용 Secret으로 주입한다. 실험용 HTTP·Redis는 사설 클러스터에서만 구동하며 운영용 TLS·노드 독립성·다중 리전 백업을 검증하지 않았다. Metrics Server의 kubelet 인증서 검사 예외도 이 실험 한정이다.
- [API](gateway.mjs)는 유효성 검사, 전역·클라이언트별 60초 제한과 큐 상한, Retry-After, 요청 키로 재접수를 제어한다. [워커](consumer.py)가 XREADGROUP을 사용하고 임대 후 XAUTOCLAIM으로 PEL 소유권을 회수한다. Lua에서 현재 소비자, 메시지와 작업 ID, 결과 유무를 확인한 뒤 결과와 XACK·XDEL을 함께 처리한다. 실패 두 번 후 DLQ로 이동한다. 모의 중단 작업은 첫 획득 후 23초 정지하도록 별도 표시했다.
- [연결 전환](connect.py)은 워커가 API와 모델의 headless DNS 응답을 사용한다. TCP 연결 실패 시에만 다른 IP를 시도한다. 이미 본문을 보낸 뒤 실패하면 메시지 재획득이 필요하다. 재추론 가능성이 있으며 저장된 결과 1개가 추론을 꼭 한 번만 했다는 뜻은 아니다.
- Redis는 AOF everysec와 비동기 복제를 쓴다. 신규 접수와 완료 후 WAIT 1 850 응답을 확인한다. 복제 확인 실패 시 503이지만 이미 데이터가 기록됐을 수 있다. 중복 요청 시 같은 ID로 기존 기록을 조회한다. 이전 응답을 읽는 것만으로는 복제나 디스크 기록이 보장되지 않는다. 대기 중 승격할 복제본이 마지막 확인을 보낸 노드와 다를 수도 있다. 인메모리 대기열과 로컬 PV만으로 무손실을 요구하는 운영 환경에는 적합하지 않다.
