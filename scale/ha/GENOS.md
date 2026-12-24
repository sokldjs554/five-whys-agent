# 제논 GenOS AI Engineer 전환형 인턴 공고 대조

[제논 공고 원문](https://genon.ninehire.site/job_posting/uIRXtx5v) · [공개 서비스](https://five-whys-ai.ykh13571.chatgpt.site/) · [V21 운영 경로](../../deploy/v21/README.md) · [직접 구현한 여섯 기능의 커밋](../../docs/desk/integration.md) · [추가 격리 검증](../../docs/desk/verification/README.md)

2026-12-24에 다시 확인한 원문을 기준으로 주요 업무 3개, 자격 요건 8개, 우대사항 6개를 대조했다. 모집은 채용 시 마감이며 6개월 인턴 후 정규직 전환이 가능한 공고다. 아래는 기술 근거와 확인 범위다. 채용 판단이나 개인 자격을 대신하지 않는다.

## 구현을 확인하는 순서

1. [공개 저장 예제](https://five-whys-ai.ykh13571.chatgpt.site/#examples/v25-timeline)에서 주문 504의 원문과 가설을 대조한다. [공개 웹 V25.7.1](../../experiments/v25-runtime/zerogpu/README.md)은 Render 워커의 최근 응답 여부와 질문 유형을 확인한다. 유휴 중에는 게이트웨이, 커넥션 풀, 느린 SQL의 정해진 예제 코드만 ZeroGPU로 보낼 수 있다. 개발자 점검에서 GPU 1회로 3.286초에 완료된 사례가 있다. 무료 할당량 초과도 관측했다.
2. [지원자가 작성한 여섯 기능](../../docs/desk/integration.md) 중 하나를 고른다. 예를 들어 [재검색](../../src/fivewhys/desk/engine.py)의 종료 조건과 [회귀 테스트](../../tests/test_desk_engine.py)를 원본 커밋과 대조한다.
3. [GPU 기록 검사기](../../deploy/verify-zerogpu.py)와 [오류 주입 테스트](../../tests/test_zerogpu_replay.py)를 확인한다. 기존 수집기가 놓친 인용 오류 등 11건을 새 검사가 거부한다. 저장된 모델 선택으로 LangGraph·MCP를 다시 실행하는 [로컬 재현 절차](../../experiments/v25-runtime/zerogpu/README.md#인용-검증-실패를-재현하는-방법)를 제공한다.

## 검증 범위

- **실패 재현과 수정**　[V25.3 검증](../../experiments/v25-runtime/README.md)에서 상담사와 상담 서비스 구분, 롤백 효과의 부분 보류, 시점 불일치를 점검했다. 기존 52개와 새 32개는 합성 자료다. 도구 선택 재사용은 격리 실험에 한정했다.

- **이전 공개 운영 기록**　[V25 웹 점검](../../experiments/v25/README.md#공개-배포-확인)과 [V21 Python 워커](../../deploy/v21/README.md)를 구분한다. V25의 개발자 점검은 큐 대기 108.927초, 총 137.113초였다. 대기 중 수동 상태 확인이 있었고 자동 복귀 시간은 분리하지 못했다.
- **코드 검토와 디버깅**　[직접 작성한 여섯 경로](../../docs/desk/integration.md)에서 입력, 실패 조건, 변경 이력과 회귀 테스트를 대조할 수 있다. 후속 검증에서 [문장과 인용 연결 오류 7종](../../experiments/v25/CLAIMS.md)을 재현해 기존 채점의 한계를 확인했다.
- **외부 평가**　[동일 질문 20쌍](../../experiments/v24-paired/README.md)에서 V21과 V24의 평균은 2.60점과 2.85점이다. 상승 3건, 유지 16건, 하락 1건이었다. 보류해 둔 8건에서는 2.50점에서 2.38점으로 낮아졌다. V25에 대한 사용자 평가는 없다.
- **격리 실험**　[Qwen 합성 평가](../../experiments/v25/README.md), [K3s 게스트 3대 실험](../../experiments/v23/K3S.md), [Kind 부하 실험](LOAD.md)은 대상과 조건이 다르다. 동시 1,000건을 세 번 제출한 Qwen 실험에서 3,000건 중 72건만 접수·완료됐고 HTTP 429 비율은 97.6%였다.

## 주요 업무

| 업무 | 확인할 수 있는 구현 | 범위 |
|---|---|---|
| GenOS 구축·운영 프로젝트 | [조사 접수와 실행, 결과 저장](../../deploy/v21/README.md), [상태 확인](https://five-whys-ai.ykh13571.chatgpt.site/api/availability) | 별도 소규모 서비스의 운영 사례다. 제논 내부 플랫폼이나 기업 고객사에서의 운영 경력은 이 프로젝트로 확인할 수 없다. |
| LLM 기반 에이전트 개발 | [Qwen 계획기](../../deploy/v20.1/backend/phase.py), [V21 어댑터](../../deploy/v21/backend/agent.py), [LangGraph](../../src/fivewhys/desk/engine.py) | Qwen이 도구 우선순위·검색어를 고른다. Python과 웹의 규칙이 인용을 검증하고 답변을 조립한다. |
| 생성형 AI 기술 구현과 PoC | [V25 5 Whys와 타임라인](../../experiments/v25/v25/insight.mjs), [V21 실제 배포 점검](../../deploy/v21/smoke.json), [모델과 임베딩 연동](../../docs/desk/verification/served.json) | 공개 조사와 실험용 별도 모델 서버의 실행 기록을 구분한다. |

## 자격 요건

| 요건 | 판단 및 근거 |
|---|---|
| 학사 이상, 2027년 2월 졸업예정자 가능 | 지원자가 학위와 졸업 시기를 직접 확인해야 한다. |
| 관련 전공 또는 준하는 개발 경험 | 프로젝트 경험으로 대조할 수 있다. [기능별 커밋·테스트](../../docs/desk/integration.md)가 작성 범위를 보여 준다. |
| LLM·RAG 기본 지식 | [BM25·벡터 후보 결합과 재정렬](../../src/fivewhys/rag/retriever.py), [범위·부정 표현 시험](../../tests/test_rag.py). 과거 보고서와 현재 로그의 역할을 분리한다. |
| 직접 코딩·디버깅 | [워커 재할당 수정](https://github.com/sokldjs554/five-whys-agent/commit/1e5a253), [실패와 중복 저장 테스트](../../tests/test_redis_recovery.py), [인용과 평가 검증](../../tests/test_evaluation.py). |
| LangChain·LangGraph 등 프레임워크 | [StateGraph의 실행·검증·재검색 분기](../../src/fivewhys/desk/engine.py)와 [공개 실행 기록](../../deploy/v21/smoke.json). LangGraph를 사용했다. 별도 LangChain 체인 구현을 전제로 하지 않는다. |
| AI 생성 코드 정확성 검토와 테스트 | [MCP 검증 추가](https://github.com/sokldjs554/five-whys-agent/commit/399b29b), [에이전트 회귀 테스트](../../tests/test_desk_engine.py), [CI](https://github.com/sokldjs554/five-whys-agent/actions/workflows/incident-desk.yml). 지원자가 직접 테스트한 원본 수정과 [추가 자동 회귀 검사](../../tests/test_v25_grounding.py)의 수행 범위는 아래에 구분했다. |
| Tool Calling·MCP | [허용 목록, 인자와 반환값 확인](../../src/fivewhys/desk/mcp_tools.py), [MCP 서버](../../src/fivewhys/mcp_server/server.py). 모델의 구조화된 계획을 애플리케이션이 검증하고 도구를 호출한다. |
| HTTP·REST API | [FastAPI에서 202 접수와 작업·결과 조회](../../src/fivewhys/desk/routes.py), [멱등성·409 충돌 테스트](../../tests/test_desk_jobs.py). 공개 HTTP 입구는 Sites이며 워커는 접수 함수를 재사용한다. |

## 우대사항

| 항목 | 근거와 한계 |
|---|---|
| 컨텍스트 관리·가드레일·평가 체계 | [재검색 이력과 종료 조건](../../src/fivewhys/desk/engine.py), [검증·보류](../../src/fivewhys/desk/evidence.py), [V10·V16 재평가 10쌍](../../experiments/five-whys/validation/PAIRED.md). 3.1점에서 4.3점으로 바뀐 값은 당시 평가다. [V21·V24 평가 20쌍](../../experiments/v24-paired/README.md)은 별도 모집군이다. [V25의 인용 단위 검사](../../experiments/v25/CLAIMS.md)는 합성 실험이다. |
| MCP 서버 개발 및 운영 | [서버 구현](../../src/fivewhys/mcp_server/server.py), [stdio 연동과 임베딩 중단 실험](../../docs/desk/verification/README.md). 공개 서버는 프로세스 내부 MCP를 쓴다. 별도 상용 MCP 서비스 장기 운영은 확인하지 않았다. |
| Redis·Kubernetes 실무 활용 | [공개 Redis Streams](../../deploy/v21/backend/dispatch.py), [Kind 다중 노드](RUNS.md), [Sentinel 복제 유실](REDIS.md). 운영 DB는 D1이다. [K3s에서 Linux VM 3대로 Qwen 조사](../../experiments/v23/K3S.md)도 실행했다. VM은 같은 러너를 공유하며 독립 클라우드 인스턴스 간 운영은 미검증이다. |
| 벡터 검색·RAG 구축 | [검색기](../../src/fivewhys/rag/retriever.py), [과거 검색 실험](../../experiments/five-whys/submission/SEARCH.md), [임베딩 계약 테스트](../../tests/test_index_contracts.py). 공개판은 해시 벡터를 쓴다. |
| LLM·임베딩 서빙 및 대규모 처리·최적화 | [Qwen + MiniLM 분리 실행, 10만 합성 벡터](../../docs/desk/verification/README.md), [1시간 Kind와 동시 제출](LOAD.md). 1,000건 동시 제출은 합성 요청이다. 별도로 [Colab T4에서 Qwen 도구 선택과 MiniLM 임베딩을 HTTP로 측정](../../experiments/v22/GPU.md)했다. [도구 선택 비교](../../experiments/v23/README.md)는 CPU에서 합성 90개와 추가 45개로 검증했다. [이전 도구 선택 Space](../../experiments/v23/ZEROGPU.md)에서 실제 GPU 응답 3건과 한도 오류 1건을 확인했다. [V25.7.1 조사 Space](../../experiments/v25-runtime/zerogpu/README.md)는 Qwen 계획을 Python의 실제 MCP 실행과 연결했다. 상시 GPU 운영과 대규모 실사용자 처리는 미검증이다. |
| 직접 실험한 사이드 프로젝트·기술 공유 | [기능 단위 원본 커밋](../../docs/desk/integration.md), [공개 코드와 재현 절차](../../docs/desk/verification/README.md). 외부 오픈소스 프로젝트에 병합된 기여 이력은 별도 사항이다. |

## 수행 범위

- 지원자가 Hugging Face Space를 만들고 배포 파일을 업로드했다. Codex가 배포 파일 대조, 공개 API 검증, GPU 기록 재실행 검사 및 오류 주입 테스트를 수행했다.

- 지원자가 [노트북](../../experiments/v22/FiveWhys_GPU.ipynb)을 직접 실행해 CPU와 Tesla T4 결과를 수집했다. [원본과 검산 방법](../../experiments/v22/GPU.md)
- 지원자는 외부 참여자를 모집하고 피드백을 수집했다. AI 도움을 받아 검색 재정렬, 조건부 재검색, MCP 반환 검증, 요청 멱등성, Redis 작업 회수, 인용 집계·채점 검증 코드를 작성하고 테스트 및 수정한 뒤 기능별로 푸시했다. [원본 변경 목록](../../docs/desk/integration.md#변경-이력과-검증-기준)
- 서비스 통합과 배포, Kind 장애 실험, KVM 기반 K3s 검증, V23 도구 선택 실험, 벡터 저장소 최적화, 별도 모델 서버 실험, V25 인용 검사 구현과 추가 재실행, V25.3 조사 범위 수정과 워커 최적화 실험은 Codex가 수행했다. GitHub Actions가 자동 회귀 검사를 실행한다. 이 실험 전체를 지원자가 직접 재현했다고 간주하지 않는다.
