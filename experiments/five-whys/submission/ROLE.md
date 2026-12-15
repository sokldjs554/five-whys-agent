# 제논 공고와 검증 범위

2026-12-15에 [GenOS AI Engineer 전환형 인턴 공고](https://genon.ninehire.site/job_posting/uIRXtx5v)를 다시 읽었다. 업무·필수·우대 구분은 [이전 항목별 대조](../validation/ROLE.md)와 같았다. 아래는 최신 실험까지 반영한 기술 근거다.

| 구분 | 공고 항목 | 근거 및 한계 |
|---|---|---|
| 업무 | GenOS 구축과 운영 | [공개 Five Whys AI](https://five-whys-ai.ykh13571.chatgpt.site/)의 익명 조사·실행 이력·피드백·휴지통·재평가를 확인했다. GenOS 또는 고객사 인프라를 운영한 경력은 확인할 수 없다. |
| 업무 | LLM 에이전트와 생성 AI PoC | Qwen의 제한된 계획을 MCP 도구로 실행한다. 모델은 도구 순서와 검색어를 선택하며 검증·최종 설명에는 서버 규칙도 사용된다. [계획기](../base/runner/backend/phase.py) |
| 필수 | 학사·졸업 시점, 관련 전공 또는 개발 경험 | 개인 이력은 별도 확인 대상이다. |
| 필수 | LLM·RAG, Python 작성·디버깅 | [검색](search/refine.py), [평가](search/score.py), [프로파일링](search/profile.py), [pdb 실습](PRACTICE.md). 이번 코드 작성과 검증 주체는 Codex다. |
| 필수 | LangChain·LangGraph | [별도 LangGraph](../../../src/fivewhys/desk/engine.py)에서 실제 Qwen과 stdio MCP를 이전에 [9회 확인](../validation/results/graph.jsonl)했다. 공개 서버의 실행 루프는 Python이며 별도 LangChain 체인 운영을 검증하지 않았다. |
| 필수 | AI 코드 검토와 테스트 | [검산기](replay.py), [UI 회귀](verify-ui.sh), [실패 보존](SEARCH.md). 지원자의 수동 리뷰 여부를 코드만으로 판단할 수 없다. |
| 필수 | Tool Calling·MCP | [서버](../../../src/fivewhys/mcp_server/server.py), [인자 검증](../../../src/fivewhys/desk/mcp_tools.py), [실행과 증거 확인](../base/runner/backend/agent.py). 플래너 출력은 제한된 형식이며 원격 멀티테넌트 MCP 운영은 미검증이다. |
| 필수 | HTTP·REST | [Worker](site/worker/main.js)의 요청·조회·소유권·멱등성, [Retry-After](site/worker/pressure.mjs), HTTP 429 처리. 일부 API는 작업 단위의 POST다. |
| 우대 | 컨텍스트·가드레일·평가 | 범위와 충돌, 다른 서비스 인용, 상태·리스, [신규 검증](search/extra.json), [평가 쌍](../validation/PAIRED.md) 분리. 감점과 통과는 규칙 판정이며 외부 독립 심사는 없다. |
| 우대 | Redis·Kubernetes | [Redis 알림과 폴링](../validation/LOAD.md)은 이전 격리 실험이다. [K3s](kube/README.md) 노드 등록·스케줄링·복제본 변경을 확인했다. Pod 기동과 HPA는 미검증이다. 두 기술의 실무 운영 경험으로 표기하지 않는다. |
| 우대 | 벡터 검색·RAG | BM25, 해시 벡터, MiniLM, RRF, 재정렬. 9개 문서 54개 청크의 작은 인덱스다. 대규모 근사 최근접 이웃 검색은 미검증이다. |
| 우대 | 모델 서빙·대규모 데이터 처리 및 최적화 | llama.cpp, ONNX Runtime, [실제 모델 부하 시험](LOAD.md). CPU 기반 경량 모델과 소규모 합성 데이터다. GPU, 다중 노드, 실제 사용자 100명 수용을 입증하지 않는다. |
| 우대 | 기술 실험·오픈소스 등 | 공개 저장소에 검증 방법·결과·한계를 기록했다. 외부 프로젝트 기여와 블로그 활동은 별도 증빙이 필요하다. |

## 수행 기록

- 사용자가 직접 수행했다고 알려 준 범위는 외부 참여자 모집, 재평가 완료 확인, V6 및 V8 동시 2건 측정과 공유다. 코드나 방문자 ID만으로 응답자 수를 추정하지 않았다.
- Codex가 수행한 범위는 운영 상태 조회와 전후 대조, 검색 후보·제한 처리·재시도 구현, 로컬 Qwen 평가, Locust, K3s 실험, 회귀 검사 및 기술 문서화다. 공개 배포에 대한 확인 범위는 [버전 표](README.md)에 기록한다.
- 사용자가 이번 새 평가와 부하·클러스터 실험을 직접 재현했다는 확인은 아직 없다. [실습 안내](PRACTICE.md)는 이후 직접 해 볼 절차다.
