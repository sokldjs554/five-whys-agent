# 제논 GenOS AI Engineer 전환형 인턴 · 구현 대조

[공고](https://genon.ninehire.site/job_posting/uIRXtx5v) · [공고 확인 당시 항목](../experiments/five-whys/submission/ROLE.md) · [실행 절차](REPRODUCE.md)

이 표는 공고 대조 당시 분류에 따른 구현과 실험 근거다. 모집 상태나 지원자의 개인 자격을 판정하지 않는다.

| 구분 | 항목 | 확인 가능한 근거 | 한계 |
|---|---|---|---|
| 업무 | GenOS 구축·운영 | [공개 조사](https://five-whys-ai.ykh13571.chatgpt.site/)와 [V19 운영 관측](FIELD.md), 익명 평가와 피드백 보존 | GenOS 운영 경력을 뜻하지 않는다. |
| 업무 | LLM 에이전트·생성 AI PoC | [Python 계획기](../experiments/five-whys/base/runner/backend/phase.py)와 [조사 실행기](../experiments/five-whys/base/runner/backend/hosted.py), CPU 기반 Qwen과 도구 실행 | 모델은 제한된 계획에 사용한다. 근거 검증과 설명 구성에 코드도 참여한다. |
| 필수 | 전공·학사·졸업 시기 등 | 저장소로 확인할 수 없는 개인 이력 | 별도 확인 필요 |
| 필수 | Python 구현과 디버깅, LLM·RAG | [분산 워커](consumer.py), [측정 코드](bench.py), [이전 검색 실험](../experiments/five-whys/submission/SEARCH.md) | 예제 장애 문서 9개, 54개 청크다. |
| 필수 | LangChain·LangGraph | [별도 그래프 실행기](../src/fivewhys/desk/engine.py), [이전 검증](../experiments/five-whys/validation/) | 공개 경량 워커와 이번 Kind 실행은 이 그래프를 사용하지 않는다. |
| 필수 | AI 코드 검토·테스트 | [검산](report.py), [실패 재현과 자동 복구](cluster/verify.py), [브라우저 테스트](browser.mjs) | 지원자 본인의 검토와 재현 여부는 따로 기록해야 한다. |
| 필수 | Tool Calling과 MCP | [stdio MCP](../src/fivewhys/mcp_server/server.py), [도구 인자 검증](../src/fivewhys/desk/mcp_tools.py), [Kind 조사 근거](results/kind3/events.jsonl) | 임의 명령 실행은 허용하지 않는다. |
| 필수 | HTTP·REST | [관리 API와 작업 상태](site/worker/main.js), [429와 Retry-After](gateway.mjs), [제한 검증](results/integrity.json) | 일부 경로는 동작 중심 RPC다. |
| 우대 | 컨텍스트·상태·가드레일·평가 | [사용자 평가 10쌍](../experiments/five-whys/validation/PAIRED.md), [자동 채점](../experiments/five-whys/submission/search/score.py), [단일 커밋 검사](integrity.py) | 이번 동시성 시험의 네 가지 질문은 일반 언어 성능 평가에 부족하다. |
| 우대 | Redis·Kubernetes | [분배와 임대](consumer.py), [런타임 리소스](cluster/lab.yaml), [HPA](cluster/hpa.yaml), [복구 시간](results/recovery.csv) | 일회용 단일 노드, 단일 Redis. 운영 HA와 GPU 무중단 배포 경험은 입증하지 않는다. |
| 우대 | 벡터 검색·임베딩 서빙 | [해시 벡터, MiniLM, RRF와 재정렬 비교](../experiments/five-whys/submission/search/) | ONNX 임베딩은 격리 실험이다. |
| 우대 | 모델 서빙·데이터 처리 최적화 | [워커·슬롯·배칭·모델 수 비교](results/lab/summary.csv), [워커별 처리량](results/kind-workers.csv) | 1,000건은 요청 시도 수다. 실제 사용자나 동시 모델 추론 수로 바꿔 표현할 수 없다. |
| 우대 | 기술 실험과 오픈소스 | [검증 절차와 원자료](REPRODUCE.md) | 외부 오픈소스 기여·블로그 이력은 따로 확인한다. |

## 수행 주체

- **사용자가 직접 했다고 공유한 작업**은 기존 외부 참여자 모집과 재평가 완료 확인, V6·V8 동시 두 건의 측정이다.
- **Codex가 실행한 작업**은 V19 참여 기능, 회귀 검사, 배포와 점검, 격리 Redis·Qwen 비교, GitHub Actions에서 Kind 실행, 자료 정리다. 공개된 측정 결과를 이력서에 사용할 때 수행자를 혼동하지 않는다.
- **사용자의 재현**은 이번 검증 시점에 확인되지 않았다. 실행한 뒤 사용자의 실행 ID, 체크아웃한 커밋, 관측한 수치와 해석을 별도로 남길 수 있다. 이번 외부 동시 접속 실험과 신규 모집은 미실시다.
