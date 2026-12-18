# Five Whys AI V20 · 근거를 따라가는 장애 조사

[**공개 서비스**](https://five-whys-ai.ykh13571.chatgpt.site/) · [**바로 실습**](https://five-whys-ai.ykh13571.chatgpt.site/practice) · [**3분 시연**](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha/REPRODUCE.md) · [**검증 보고서**](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha/README.md) · [**실행 24건**](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha/RUNS.md) · [**제논 공고 대조**](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha/GENOS.md)

### V20.1 워커에서 달라진 점

[구현과 검증 기록](https://github.com/sokldjs554/five-whys-agent/tree/8eac03a865187f5651c77615f5510de867988c91/docs/desk/evidence-validation) · [Python 코드](https://github.com/sokldjs554/five-whys-agent/blob/8eac03a865187f5651c77615f5510de867988c91/src/fivewhys/desk/evidence.py) · [209건 CI](https://github.com/sokldjs554/five-whys-agent/actions/runs/50221456644) · [모델 비교 재현](https://github.com/sokldjs554/five-whys-agent/blob/8eac03a865187f5651c77615f5510de867988c91/scripts/evidence/replay.sh)

**HTTP 504와 요청 번호 504를 구분합니다.** 공개 개발자 점검에서 HTTP 504는 게이트웨이 로그를 인용했습니다. 요청 번호 504는 서비스 수준의 증상만 제시하고 개별 요청에 대한 판단을 보류했습니다. 두 건 모두 실제 Qwen을 호출했고 참여자 통계에서 제외했습니다.

- [점검 원본 2건](https://github.com/sokldjs554/five-whys-agent/blob/8eac03a865187f5651c77615f5510de867988c91/docs/desk/evidence-validation/public.jsonl) · 격리 Qwen 8문항 비교에서 모델 호출 7회 → 6회. 서비스명이 없는 요청 번호 질문을 추론 전에 보류했습니다.
- 개발 중 발견한 경계 사례 11/22 → 22/22. 이 22건은 209건에 포함됩니다. 외부 참여자의 만족도는 아래 V10·V16 평가에 한정합니다.
- 웹 릴리스 V20 · 워커 V20.1 · [적용 소스 af7c8f0](https://github.com/sokldjs554/five-whys-agent/commit/af7c8f0b14042eb6a86fb64daf11cac82bc200a6). main은 Render가 검증하는 기반 소스를 유지합니다. [통합 브랜치](https://github.com/sokldjs554/five-whys-agent/tree/integration/evidence-validation)에서 변경 이력과 배포 패키지를 관리합니다.

### 기존 검증 자료

주문 서비스 장애를 한국어로 질문하면 Qwen이 조사 계획을 세우고 Python 에이전트가 MCP로 로그, 배포, 과거 보고서를 조사합니다. 인용에서 원문을 확인하고 근거가 충돌할 때는 보류 사유를 볼 수 있습니다. [저장된 조사 열기](https://five-whys-ai.ykh13571.chatgpt.site/#examples/qwen-after-reply-0)에서는 서버 기동을 기다릴 필요가 없습니다.

| 검증 환경 | 실제 결과와 한계 |
|---|---|
| [공개 V20](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha/STARTUP.md) | 무료 서버 유휴 후 평균 50.64초로 V19 재측정 36.83초보다 느렸습니다. V20에서 준비 후 같은 질문은 2.46초, 다른 질문은 4.19초였습니다. 각 두 번의 개발자 점검입니다. |
| [실제 외부 평가](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/experiments/five-whys/validation/PAIRED.md) | 기존 V10과 V16 로직 재평가 10쌍에서 3.1→4.3점, 5쌍 상승·5쌍 유지입니다. V20을 새로 평가한 결과는 없습니다. |
| [자동 검색 평가](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/experiments/five-whys/submission/SEARCH.md) | 이전 60문항 × 3회 실험에서 V16→V18 Recall@5는 75.8%→100%였습니다. 소규모 주문 장애 자료에 한정합니다. |
| [Kind 1시간 실제 Qwen](https://github.com/sokldjs554/five-whys-agent/actions/runs/49781490137) | 워커 노드 3개에서 0.5 RPS로 배경 요청 1,801건을 완료했습니다. 장애·배포 18회, 저장 누락·중복 관측 0건, p95 0.776초, p99 13.691초입니다. 통신 오류 후 재시도를 포함합니다. |
| [Redis와 노드 복구](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha/REDIS.md) | [Primary 노드 중단](https://github.com/sokldjs554/five-whys-agent/actions/runs/49779837351) 3회에서 승격은 4.13~4.87초였습니다. 별도 복제 단절 시험에서는 복제 확인을 받지 못한 쓰기가 매회 10건씩 유실됐습니다. |
| [동시 제출 한계](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha/LOAD.md) | 최종 구성에서 1,000건 동시 제출 × 3회 시도 중 Qwen 72건 완료, 97.6% 큐 거절입니다. 무모델 인프라 수치는 따로 기록했습니다. |

**실험 범위**　공개 서버는 Sites와 무료 Render를 사용합니다. Kubernetes·Sentinel은 GitHub Actions의 단일 물리 호스트에서 실행한 격리 실험입니다. 합성 동시 요청을 실제 참여자 수로 집계하지 않습니다.

[아키텍처와 공개 화면](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha/DEPLOYMENT.md) · [V20 소스·원자료](https://github.com/sokldjs554/five-whys-agent/tree/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha) · [재현 명령과 디버깅](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha/REPRODUCE.md) · [검산 워크플로](https://github.com/sokldjs554/five-whys-agent/actions/workflows/v20-verify.yml) · [외부 평가 안내](https://five-whys-ai.ykh13571.chatgpt.site/participate)

![격리된 실제 Qwen 요청의 처리량과 응답 시간, HTTP 429](https://raw.githubusercontent.com/sokldjs554/five-whys-agent/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha/results/burst-model.svg)

## 코드와 실행 구분

- 검증 자료는 [9545719](https://github.com/sokldjs554/five-whys-agent/tree/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha), 최종 클러스터 실행은 [9637655](https://github.com/sokldjs554/five-whys-agent/tree/9637655d08ff791b54af409864c6ad28277a2b9c/scale/ha)입니다. [웹·워커 배포 버전](https://github.com/sokldjs554/five-whys-agent/blob/95457195b0d9d5935a4c6111d5bd82aa7aa923a4/scale/ha/DEPLOYMENT.md)은 각 빌드와 별도로 대조합니다.
- [장애 주입](https://github.com/sokldjs554/five-whys-agent/actions/workflows/multi.yml)과 [동일 부하 비교](https://github.com/sokldjs554/five-whys-agent/actions/workflows/paired.yml)는 main에서 수동 실행합니다. 무거운 검증은 일반 수정마다 실행하지 않습니다.
- [이전 GitHub Pages](https://sokldjs554.github.io/five-whys-agent/desk/)는 저장된 기록 재생용입니다. 현재 서비스는 상단의 공개 서비스 링크입니다.
- GitHub 첫 화면은 .github/README.md를 사용합니다. 루트 README와 원래 실험은 공개 워커의 빌드 입력 검증을 위해 보존했습니다.
