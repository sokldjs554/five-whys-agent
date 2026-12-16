# 제논 공고 대조와 직접 검산 범위

[GenOS AI Engineer 전환형 인턴 원문](https://genon.ninehire.site/job_posting/uIRXtx5v)을 2026-12-16 다시 읽어 주요 업무·자격 요건·우대 사항을 대조했다. 이 표의 목적은 코드나 원자료로 확인할 수 있는 부분을 구분하는 것이다.

| 구분 | 공고 항목 | 구현·검증 자료 | 증거의 경계 |
|---|---|---|---|
| 업무 | GenOS 구축·운영 프로젝트 | [공개 서비스와 격리 환경의 구조](DEPLOYMENT.md), [참여 화면](results/live/intro-390.png) | 제논 내부 플랫폼 운영 이력은 없다. |
| 업무 | LLM 에이전트와 생성형 AI PoC | [Qwen 계획기](adapter/backend/phase.py), [워커](adapter/backend/hosted.py), [실제 웹](https://five-whys-ai.ykh13571.chatgpt.site/) | Qwen은 도구 순서와 검색어를 고른다. 근거 검증·답변 조립에도 Python 및 JS 규칙이 관여한다. |
| 필수 | 학사 이상, 전공 또는 준하는 개발 경험 | 코드·실험만 확인 가능 | 학위, 졸업 시기와 개인 요건은 본인 확인 사항이다. |
| 필수 | LLM과 RAG | [자동 평가·검색 비용](../../experiments/five-whys/submission/SEARCH.md), [현재 정책](../../experiments/five-whys/submission/site/worker/policy.mjs) | 예제 자료와 소규모 검색 실험이다. |
| 필수 | Python 작성과 디버깅 | [소비자](consumer.py), [연결 실패 수정](connect.py), [중단한 원실험](results/aborted-node/events.jsonl) | 코드 실행과 수정은 Codex가 수행했다. |
| 필수 | LangChain·LangGraph | [원본 그래프](../../src/fivewhys/desk/engine.py), [이전 검증](../../experiments/five-whys/validation/) | 공개 경량 워커와 V20 부하 실험은 자체 실행 루프를 쓴다. |
| 필수 | AI 생성 코드 검토 및 검증 | [재시도·통계 테스트](site/scripts/field-test.mjs), [모바일 회귀](browser.mjs), [분위수 재계산](verify.py) | 지원자가 직접 검토·재현한 범위는 별도 기록이 필요하다. |
| 필수 | Tool Calling·MCP | [인자 제약](../../src/fivewhys/desk/mcp_tools.py), [사용량·도구 기록](adapter/backend/phase.py) | 허용한 도구와 합성 자료로 제한한다. |
| 필수 | HTTP·REST API | [소유권·요청 ID·상태](site/worker/main.js), [격리 API](gateway.mjs) | 조사 실행·완료 등 일부 경로는 RPC 형태다. |
| 우대 | 컨텍스트·가드레일·검증 및 평가 | [재평가 10쌍](../../experiments/five-whys/validation/PAIRED.md), [일치성 판정](test.py), [실제 기기 폭별 시험](https://github.com/sokldjs554/five-whys-agent/actions/runs/49762450161) | 브라우저 뷰포트 시험이며 실기기나 새로운 외부 참여자 평가는 아니다. |
| 우대 | MCP 서버 개발과 운영 | [stdio 구현](../../src/fivewhys/mcp_server/server.py), [세션 수명과 읽기 전용 인덱스](adapter/backend/phase.py) | 공개 서버는 프로세스 내부 전송이다. 독립된 상용 MCP 서비스 운영은 검증하지 않았다. |
| 우대 | Redis·Kubernetes | [실제 배치](results/drain/before.txt), [PVC 및 재배치](results/drain/events.jsonl), [복제 손실 재현](results/durability.jsonl) | 단일 물리 호스트의 일회용 다중 노드 Kind다. 운영 DB는 Redis가 아니다. |
| 우대 | 벡터 검색과 RAG 구축 | [BM25·벡터·재정렬](../../experiments/five-whys/submission/search/), [비교표](../../experiments/five-whys/submission/SEARCH.md) | 소규모 합성 문서 기반이다. |
| 우대 | LLM·임베딩 서빙, 대규모 처리·최적화 | [Qwen 서버](Dockerfile), [부하 원자료](results/paired/), [이전 임베딩 실험](../../experiments/five-whys/submission/search/) | CPU 추론과 격리 ONNX 실험이다. 1,000건은 HTTP 시도 수이고 수천 명의 실제 사용자, GPU 서빙이나 대용량 데이터 운영을 증명하지 않는다. |
| 우대 | AI·에이전트 기술 직접 실험 | [실험 코드와 근거 자료](README.md), [재현 절차](REPRODUCE.md) | 프로젝트 기여와 지원자의 직접 재현을 구분해야 한다. |

## 수행 주체

- 사용자가 서비스 요구사항·검증 조건을 정하고 외부 모집과 재평가 완료, V19 단일 지연 사례를 전달했다.
- Codex가 V20 변경, 배포, 격리된 합성 실험·실패 분석·회귀 검증, 공개 화면 확인과 통계 검산을 수행했다. CI 실행은 GitHub 호스팅 러너에서 이루어졌다.
- 지원자가 이번 실험을 직접 재현했다는 별도 기록은 아직 없다. 재현 시 브랜치·SHA·실행 링크·조건·차이를 남기면 서로 구분할 수 있다.
