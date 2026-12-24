# Five Whys AI · 근거를 따라가는 장애 조사

주문 장애를 한국어로 질문하면 Qwen이 조사 계획을 세우고 Python 에이전트가 MCP로 로그, 배포 이력과 과거 보고서를 조회합니다. 인용 번호로 원문을 열고, 근거가 부족하면 어떤 자료가 더 필요한지 확인할 수 있습니다.

[**공개 서비스**](https://five-whys-ai.ykh13571.chatgpt.site/) · [**저장된 조사 바로 열기**](https://five-whys-ai.ykh13571.chatgpt.site/#examples/v25-timeline) · [**실습**](https://five-whys-ai.ykh13571.chatgpt.site/practice) · [**3분 시연 순서**](../scale/ha/REPRODUCE.md)

[**제논 공고 17개 항목과 구현 대조**](../scale/ha/GENOS.md) · [직접 구현한 여섯 기능의 변경 이력](../docs/desk/integration.md) · [인용 오류 재현과 수정 검증](../experiments/v25/CLAIMS.md)

| 확인할 내용 | 코드와 실행 근거 |
|---|---|
| 직접 작성하고 디버깅한 부분 | AI 도움을 받아 구현한 [검색 재정렬, LangGraph 재검색, MCP 반환 검증, HTTP 멱등성, Redis 회수, 인용 평가](../docs/desk/integration.md)를 커밋과 테스트로 연결했습니다. |
| 검증기가 잘못된 인용을 놓치면? | [Qwen 기록 3개](../experiments/v25-runtime/zerogpu/README.md#인용-검증-실패를-재현하는-방법)로 LangGraph와 MCP를 다시 실행했습니다. 기존 수집기가 통과시킨 [오류 11종](../tests/test_zerogpu_replay.py)을 모두 거부했습니다. |
| 공개 운영과 격리 실험 | [V25.7.1 공개 조사](../experiments/v25-runtime/zerogpu/README.md) · [이전 사용자 평가 20쌍](../experiments/v24-paired/README.md) · [K3s 가상 머신 3대](../experiments/v23/K3S.md) · [Kind 합성 부하와 처리 한계](../scale/ha/LOAD.md) |

**공개 웹 V25.7.1**　저장된 조사에서는 모델 호출 없이 인용 원문을 볼 수 있습니다. 새 조사에서는 Render 워커가 유휴 상태일 때 지원하는 세 유형에 ZeroGPU를 사용할 수 있습니다. 주문 504 개발자 점검 1건에서 Qwen 1회, 인용 7개, 서버 완료 3.286초를 기록했습니다. 무료 한도 초과와 저장 자료로 전환한 사례도 있습니다.

## 버전별 검증

[**V25.6 · 유휴 복귀와 CPU 서버 검증**](../experiments/v25-runtime/HOSTING.md)　공개 경로에서 유휴 중 저장 근거 대조 5.45초, 복귀 후 별도 첫 Qwen 조사 20.24초, 다음 조사 2.42초가 걸렸습니다. 각 1회 측정했습니다. 별도 컨테이너에서 Qwen을 14회 호출해 재시작 전후 7개 유형의 답변과 인용 일치를 확인했습니다.

[**V25.3 · 질문 범위 오류 수정과 응답 시간 검증**](../experiments/v25-runtime/README.md)　설명 대상과 장애 서비스, 원복 효과, 상대 날짜를 구분했습니다. 수정에 사용한 합성 질문 20개는 17 → 20개, 수정 전에 따로 고정한 12개는 5 → 12개가 기준을 통과했습니다. 각 조건을 3회 반복했습니다.

[**V25 · 근거별 타임라인과 5 Whys**](../experiments/v25/README.md) · [판정 기준](../experiments/v25/evaluate.mjs) · [재현 스크립트](../experiments/v25/replay.sh)

V25는 주문 장애 예제에서 배포와 여섯 종류의 로그를 시간순으로 보여 줍니다. 별도 합성 질문 12개 중 기준 충족은 V24 4건, V25 첫 검사 10건이었습니다. 실패 두 건을 수정한 뒤 새로 작성한 10개는 V24 3건, V25 10건이었습니다. V25의 사용자 만족도는 아직 측정하지 않았습니다.

[**V24 재평가 20쌍**](../experiments/v24-paired/README.md) · [집계 검산](../experiments/v24-paired/verify.py) · [Qwen 합성 질문 실험](../experiments/v24/README.md)

같은 질문의 전체 만족도는 **2.60 → 2.85 / 5**였습니다. 3건 상승, 16건 유지, 1건 하락했습니다. 상승은 개선에 참고한 질문에서만 관찰됐습니다. 따로 남겨 둔 8건은 2.50 → 2.38로 일반화 효과를 확인하지 못했습니다.

[**ZeroGPU 공개 시연**](https://huggingface.co/spaces/ghqrh/five-whys-router) · [**실측 응답과 한도 오류**](../experiments/v23/ZEROGPU.md)

공개 Gradio API에서 Qwen과 MiniLM으로 첫 조사 도구를 선택합니다. GPU 응답 3건을 확인했고 네 번째 호출은 비로그인 한도에 걸렸습니다. 실제 사고 조사와 피드백은 위 공개 서비스에서 이용할 수 있습니다.

[**공개 로그 8종 검증**](../experiments/v22/README.md) · [**Colab T4 실측과 원본**](../experiments/v22/GPU.md) · [실행 노트북](../experiments/v22/FiveWhys_GPU.ipynb)

Colab에서 Qwen의 첫 도구 선택을 측정했습니다. 예열 후 단건 HTTP 중앙값은 CPU FP32 808.5ms, T4 FP16 40.7ms였습니다. 첫 T4 요청은 6.99초였고, 두 환경 모두 합성 질문 4개 중 2개에서 올바른 도구를 골랐습니다.

[**K3s 가상머신 3대 실행**](../experiments/v23/K3S.md) · [**한국어 첫 도구 선택 실험**](../experiments/v23/README.md) · [**기존 평가 10쌍과 신규 평가 방법**](../experiments/v23/STUDY.md)

V23 격리 실험에서는 한 GitHub 러너의 KVM 게스트 3대에서 Qwen 조사를 실행했습니다. [워커 VM을 세 차례 정지](https://github.com/sokldjs554/five-whys-agent/actions/runs/50742578446)했을 때 다른 워커가 정지 중 요청 3건을 처리했고, 재개 후 12~13초에 새 조사 응답을 확인했습니다. 별도 CPU 합성 평가에서 한국어 지시와 후보 제한을 적용한 Qwen은 90개 중 40개를 맞혔고, 규칙과 검색을 결합하면 82개를 맞혔습니다. 추가 45개 중 결합 방식은 35개를 맞혔습니다. 이 실험 당시 공개 웹은 V21이었습니다.

## 통합 코드와 검증 결과

[**전체 회귀 검사**](https://github.com/sokldjs554/five-whys-agent/actions/workflows/incident-desk.yml)　[여섯 기능의 커밋과 재현 방법](../docs/desk/integration.md) · [V21 배포 PR](https://github.com/sokldjs554/five-whys-agent/pull/6)

| 확인할 질문 | 구현 |
|---|---|
| 무관한 보고서가 검색되면 어떻게 처리할까? | [검색 순위 조정](../src/fivewhys/rag/retriever.py) · [조건부 재검색](../src/fivewhys/desk/engine.py) · [MCP 응답 검증](../src/fivewhys/desk/mcp_tools.py) |
| 요청이 반복되거나 처리 중 워커가 교체되면? | [FastAPI 멱등성](../src/fivewhys/desk/jobs.py) · [Redis Streams 작업 회수와 결과 저장](../scale/ha/consumer.py) |
| 같은 로그를 반복 인용하거나 잘못된 채점 결과가 오면? | [고유 로그 기준 집계](../src/fivewhys/evaluation/harness.py) · [LLM 채점 검증](../src/fivewhys/evaluation/judge.py) |

**공개 웹 V25.7.1 · Render 워커 V21** [V25 공개 점검과 한계](../experiments/v25/README.md#공개-배포-확인) · [여섯 기능의 적용 범위와 공개 검증 기록](../deploy/v21/README.md) · [실시간 버전 확인](https://five-whys-ai.ykh13571.chatgpt.site/api/availability)

**별도 실험**　[Qwen과 MiniLM을 연결한 뒤 임베딩 서버 중단·재시작 검증](../docs/desk/verification/README.md) · [합성 벡터 10만 행까지 색인 검증](../docs/desk/verification/vectors.json)

32,768개 벡터를 32개씩 추가할 때 전체 행렬 복사를 줄여 색인 중앙값이 4,790ms에서 36ms로 줄었습니다. 검색 중앙값은 3.19ms에서 3.68ms로 늘었습니다. 이 변경은 공개 V21과 분리해 검증했습니다.

아래의 참여자 평가, 모델 실험과 클러스터 부하 수치는 각 실험 당시 버전의 결과입니다.

[배포 구조와 검증 자료](../scale/ha/README.md) · [Kind 실행 24건](../scale/ha/RUNS.md) · [제논 공고 대조](../scale/ha/GENOS.md)

### V20.1 워커에서 달라진 점

[구현과 검증 기록](https://github.com/sokldjs554/five-whys-agent/tree/8eac03a865187f5651c77615f5510de867988c91/docs/desk/evidence-validation) · [Python 코드](https://github.com/sokldjs554/five-whys-agent/blob/8eac03a865187f5651c77615f5510de867988c91/src/fivewhys/desk/evidence.py) · [209건 CI](https://github.com/sokldjs554/five-whys-agent/actions/runs/50221456644) · [모델 비교 재현](https://github.com/sokldjs554/five-whys-agent/blob/8eac03a865187f5651c77615f5510de867988c91/scripts/evidence/replay.sh)

**HTTP 504와 요청 번호 504를 구분합니다.** 공개 개발자 점검에서 HTTP 504는 게이트웨이 로그를 인용했습니다. 요청 번호 504는 서비스 수준의 증상만 제시하고 개별 요청에 대한 판단을 보류했습니다. 두 건 모두 실제 Qwen을 호출했고 참여자 통계에서 제외했습니다.

- [점검 원본 2건](https://github.com/sokldjs554/five-whys-agent/blob/8eac03a865187f5651c77615f5510de867988c91/docs/desk/evidence-validation/public.jsonl) · 격리 Qwen 8문항 비교에서 모델 호출 7회 → 6회. 서비스명이 없는 요청 번호 질문을 추론 전에 보류했습니다.
- 개발 중 발견한 경계 사례 11/22 → 22/22. 이 22건은 209건에 포함됩니다. 외부 참여자의 만족도는 아래 V10·V16 평가에 한정합니다.
- [워커 적용 소스 af7c8f0](https://github.com/sokldjs554/five-whys-agent/commit/af7c8f0b14042eb6a86fb64daf11cac82bc200a6) · [Render 고정 빌드 입력 4848706](https://github.com/sokldjs554/five-whys-agent/commit/484870609a444249f880bdd12ca9dfc212e5f4d3) · [재빌드 주의사항](../docs/desk/integration.md#배포-경계)

### 기존 검증 자료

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
