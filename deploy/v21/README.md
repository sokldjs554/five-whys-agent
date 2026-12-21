# 공개 서비스 V21

[서비스](https://five-whys-ai.ykh13571.chatgpt.site/) · [웹과 워커 버전 확인](https://five-whys-ai.ykh13571.chatgpt.site/api/availability) · [배포된 Python 소스](https://github.com/sokldjs554/five-whys-agent/tree/11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb/deploy/v21) · [점검 측정값](smoke.json) · [기능별 원본 커밋과 테스트](../../docs/desk/integration.md)

이 문서는 배포 커밋을 기준으로 한다. main의 [추가 검증과 색인 변경](../../docs/desk/verification/README.md)은 격리 환경에서만 실행했다.

공개 웹은 별도 Sites 소스 커밋 `20eb839`, Render 워커는 `release/five-whys-v21`의 `11d0f80`을 사용한다. 무료 웹 인스턴스 한 개에서 Qwen2.5-0.5B-Instruct Q4_0 한 슬롯을 실행한다. 기존 V20.1 워커는 새 작업을 가져갈 수 없다. 무료 인스턴스가 유휴 상태가 되면 첫 요청에 준비 시간이 추가될 수 있다.

## 공개 경로

| 기능 | 적용 범위 |
|---|---|
| RAG | [검색기](../../src/fivewhys/rag/retriever.py)가 BM25와 벡터 후보를 합치고 질문과 문서의 관련성에 따라 다시 정렬한다. |
| LangGraph | [에이전트](backend/agent.py)가 [그래프](../../src/fivewhys/desk/engine.py)를 호출한다. 필요한 과거 자료가 부족하면 조건에 따라 최대 두 번 재검색한다. |
| MCP | [도구 응답](../../src/fivewhys/desk/mcp_tools.py)을 검증한다. 결과의 실행 기록에서 검증한 도구 수와 재검색 횟수를 확인할 수 있다. |
| 중복 접수 방지 | 공개 HTTP 서버는 Sites다. 같은 세션과 요청 키로 재전송하면 D1에 저장된 작업을 반환하고 내용 충돌은 409로 거절한다. 워커는 [FastAPI 접수 함수와 임시 SQLite](backend/dispatch.py)로 같은 임대 건의 중복 실행을 막는다. |
| Redis Streams | D1이 영구 대기열과 결과를 관리한다. 워커는 무료 Render Key Value에서 작업별 Streams의 소유권, 회수, 승인과 실패 큐 로직을 사용한다. 질문 원문과 평가는 Redis에 저장하지 않는다. 연결 장애 시 D1으로 처리할 수 있다. 무료 Redis에는 영속성과 Sentinel이 없다. |
| 평가 | [인용 집계와 검토](backend/review.py)가 중복 로그를 구분한다. ‘AI 초안 검토’를 선택하면 답변 초안의 첫 인용 문장과 해당 근거를 Qwen으로 추가 대조한다. 같은 모델의 참고 판단이며 최종 답변, 사용자 만족도와 별개다. |

## 공개 확인 결과

개발자 테스트로 표시한 합성 질문을 순차 실행했다. 각 셀은 한 번의 실측이다. 고객 성과, 지속 처리량 또는 유휴 복귀 평균으로 해석할 수 없다.

| 사례 | 최초 V21 | 수정한 V21 | 최종 결과 |
|---|---:|---:|---|
| 주문 504, AI 초안 검토 선택 | 61.45초 | 29.25초 | 답변, 모델 2회, MCP 3건, 배포·로그·과거 보고서 인용 |
| 두 보고서 근본 원인 비교 | 18.59초 | 11.04초 | 답변, 모델 1회, MCP 2건, 보고서 2개 인용 |
| 매출 손실 금액 | 0.40초 | 0.31초 | 판단 보류, 모델 0회 |

최초 빌드에서 선택 검토가 35초에 시간 초과됐고 웹의 최종 검증 단계가 워커의 상세 내역을 지웠다. 첫 인용에 필요한 자료로 입력을 줄이고 대기 상한을 60초로 조정했다. 최종 공개 검토는 약 10초에 완료됐고 실행 기록에도 표시됐다. 모델 속도와 자체 평가 점수에는 변동이 있다. 같은 키의 재전송은 200과 같은 작업 ID를, 타 세션의 조회는 404를 반환했다.

두 답변은 모두 재검색 0회였다. 재검색 분기, 같은 키의 내용 충돌, Redis 작업 회수와 실패 큐는 격리 환경에서 검증했다. 실제 Qwen과 임시 Redis를 사용한 8건에서 V20.1 비교 자료의 답변·보류 상태와 인용 키가 일치했다. 답변 문장 전체의 동일성이나 장애 시 무손실을 보장하지 않는다. 공개 서비스에 장애를 주입하거나 부하를 가하지 않았다.

## 검증과 재빌드

기존 워커의 고정 체크섬은 변경된 소스와 패키지 입력을 거부했다. V21은 배포할 커밋에서 74개 입력 목록을 검토해 고정하고, Render 빌드 시작 시 목록 자체의 해시를 먼저 확인한다. llama.cpp와 원본 모델 다운로드도 별도로 검증한다. 별도 사본에서 입력 파일 한 바이트 변경 시 검사가 실패했다.

Linux x86-64, Python 3.12 가상환경, Redis 7 이상에서 실행한다. 모델 빌드는 외부 다운로드와 로컬 디스크를 사용한다. 운영 키는 필요 없다.

```bash
git switch --detach 11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb
echo "c34bb1bc765d767a8eadb3c7610f3add26398c3b0fa426d7acfb07b1cc4e3cfe  deploy/v21/SHA256SUMS" | sha256sum --check
export QWEN_SIZE=0.5
bash deploy/v21/build.sh
bash deploy/v21/check.sh
```

Render 빌드 명령은 `echo "$V21_MANIFEST_SHA256  deploy/v21/SHA256SUMS" | sha256sum --check && bash deploy/v21/build.sh`이며 시작 명령은 `PYTHONPATH=deploy/v21:src exec python -u -m backend.hosted`이다. 배포 비밀과 내부 연결 주소는 호스팅 환경에만 둔다.

자동 배포는 꺼 두었다. 패키지 메타데이터인 루트 README도 검사 대상이다. 문서를 갱신한 main의 목록과 운영 커밋의 목록은 서로 다르다. 다음 배포는 변경 검토 후에만 `python deploy/v21/manifest.py --refresh`로 목록을 갱신하고 차이와 테스트를 확인한 뒤 새 커밋과 검증한 해시를 함께 지정한다. 빌드 중 자동 갱신하지 않는다. 롤백 시 웹과 워커의 호환 버전과 키를 함께 복원하고 대기 중인 작업을 확인한다. D1 재생성이나 스키마 변경은 필요 없다.
