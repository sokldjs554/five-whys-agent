# 장애 조사와 복구 경로 검증

[통합 PR #5](https://github.com/sokldjs554/five-whys-agent/pull/5) · [Actions 실행 목록](https://github.com/sokldjs554/five-whys-agent/actions/workflows/incident-desk.yml) · [실행 스크립트](../../scripts/evidence/check.sh) · [공개 서비스](https://five-whys-ai.ykh13571.chatgpt.site/)

같은 질문이 두 번 접수되거나, 검색한 문서가 현재 장애와 맞지 않거나, 처리 중 워커가 교체되면 어떤 일이 생길까? 아래 표에서 각 변경의 구현과 실패 조건을 함께 확인할 수 있다.

## 변경 이력과 검증 기준

| 경로 | 확인한 동작 | 회귀 테스트 | 원본 커밋 |
|---|---|---|---|
| [RAG 재정렬](../../src/fivewhys/rag/retriever.py) | RRF 후보에 본문 관련성, 서비스, 증상, 요청한 섹션을 반영한다. 질문에서 제외한 원인에 감점을 준다. | [부정 표현, 재발 방지, 동점 순서](../../tests/test_rag.py) | [7338c4b](https://github.com/sokldjs554/five-whys-agent/commit/7338c4b) |
| [LangGraph](../../src/fivewhys/desk/engine.py) | 현재 로그를 확인했고 과거 근거가 부족할 때만 다른 검색어로 최대 두 번 재검색한다. | [재시도 성공, 반복 검색어 및 충돌 시 중단](../../tests/test_desk_engine.py) | [7bf7637](https://github.com/sokldjs554/five-whys-agent/commit/7bf7637) |
| [MCP](../../src/fivewhys/desk/mcp_tools.py) | 요청 조건과 다른 서비스, 시간대가 없는 시각, 빈 문서 및 비정상 점수를 거부한다. 동일한 키에 내용이 다르면 충돌로 분류한다. | [도구 결과 검증](../../tests/test_mcp_tools.py) | [2f8267a](https://github.com/sokldjs554/five-whys-agent/commit/2f8267a) · [399b29b](https://github.com/sokldjs554/five-whys-agent/commit/399b29b) |
| [FastAPI](../../src/fivewhys/desk/routes.py) · [SQLite](../../src/fivewhys/desk/jobs.py) | 같은 키와 요청에는 저장한 작업을 돌려준다. 같은 키로 질문이나 엔진을 바꾸면 HTTP 409를 반환한다. | [동시 요청, 재시작 및 트랜잭션 롤백](../../tests/test_desk_jobs.py) | [7a1854e](https://github.com/sokldjs554/five-whys-agent/commit/7a1854e) |
| [Redis 게이트웨이](../../scale/ha/gateway.mjs) · [워커](../../scale/ha/consumer.py) | 작업과 Streams 메시지를 연결한다. 회수 후 이전 소유자의 결과 저장을 거부한다. 잘못된 메시지는 실패 큐에 격리한다. | [워커 중단, 재할당, 중복 필드 및 Redis 재시작](../../tests/test_redis_recovery.py) | [30b6ce2](https://github.com/sokldjs554/five-whys-agent/commit/30b6ce2) · [1e5a253](https://github.com/sokldjs554/five-whys-agent/commit/1e5a253) |
| [평가 집계](../../src/fivewhys/evaluation/harness.py) · [LLM 채점](../../src/fivewhys/evaluation/judge.py) | 로그 ID 단위로 인용을 평가한다. 채점 응답의 중복 키, 잘못된 타입, 1~5 범위 밖 점수와 빈 근거를 거부한다. | [인용 및 모의 채점 응답](../../tests/test_evaluation.py) | [6a80172](https://github.com/sokldjs554/five-whys-agent/commit/6a80172) |

## 공개 배포 이후 검증

[격리 환경 재현과 실패 사례](verification/README.md)에서 모델·MCP 경계와 벡터 저장소 검사 11건을 추가했다. V25에서 [문장별 근거 회귀 검사](../../experiments/v25/CLAIMS.md) 9건을 추가했다. 현재 전체 검사 하한은 629건이다. 아래 609건은 최초 통합 당시의 결과다.

## 결과를 읽는 법

- **자동 회귀 검사** — Python 3.12.14, Node 24.22.3, Redis 7.2.17의 격리 환경에서 통합 스크립트로 609건이 통과했다. 실패와 건너뛰기는 0건이다. Redis 복구 61건과 평가 51건은 전체에 포함된다. 로컬 실행은 60.60초, [GitHub Actions의 Redis 7.0.15 실행](https://github.com/sokldjs554/five-whys-agent/actions/runs/50698775460/job/156442582541)은 42.12초였다. 두 수치는 테스트 전체의 소요 시간이다.
- **인용 평가** — 유효 로그 한 건과 없는 로그 한 건을 인용하면 정밀도는 1/2이다. 유효 로그를 세 번 인용해도 1/2로 유지되며 중복률은 2/4가 된다. 이 수치는 로그 존재 여부와 장애 시간 범위를 검증한다. 인용문이 답변의 인과관계를 입증하는지는 별도 평가가 필요하다.
- **장애 복구** — 일회용 Redis와 로컬 Node 게이트웨이를 사용한다. 워커 재할당 후 중복 저장 방지를 검사한다. 모델 추론의 정확히 한 번 실행이나 Sentinel 장애 전환 시 무손실을 보장하지 않는다. [이전 장애 실험](../../scale/ha/REDIS.md)에는 복제 지연과 유실 사례가 있다.
- **실제 참여자** — [V10·V16 평가 10쌍](../../experiments/five-whys/validation/PAIRED.md)의 전체 만족도는 3.1점에서 4.3점으로 변했다. 당시 익명 방문자 ID는 한 개였다. 이 자료로 고유 인원이나 이번 통합본의 만족도를 추정하지 않는다.
- **모델과 부하** — 이 CI는 Claude 유료 API와 공개 Qwen 워커를 호출하지 않는다. [기존 Qwen 비교](evidence-validation/README.md), [Kind 합성 부하](../../scale/ha/LOAD.md) 및 [실행 원본](../../scale/ha/RUNS.md)은 각각 당시 버전의 기록이다.

## 재현

Ubuntu 24.04, Python 3.12, Node 24, npm, Redis 서버 7.x가 기준이다. Redis는 로컬에서 프로세스를 시작할 수 있어야 한다. 운영 DB 주소와 API 키는 필요 없다.

```bash
git clone https://github.com/sokldjs554/five-whys-agent.git
cd five-whys-agent
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,desk-cache]'
npm ci --prefix scale/ha --ignore-scripts --no-audit --no-fund
redis-server --version
bash scripts/evidence/check.sh
```

개별 오류를 재현하려면 같은 가상환경에서 아래 명령을 실행한다.

```bash
python -m pytest -o addopts='' -q -rs tests/test_evaluation.py
python -m pytest -o addopts='' -q -rs tests/test_redis_recovery.py
python -m pytest -o addopts='' -q tests/test_desk_engine.py -k historical_retry
```

기존 CI의 Redis 서비스 컨테이너만으로는 테스트가 별도 프로세스를 띄울 실행 파일과 게이트웨이 모듈이 준비되지 않았다. 로컬에서 Node 모듈이 없는 상태로 복구 테스트 한 건의 건너뛰기를 재현했다. [새 워크플로](../../.github/workflows/incident-desk.yml)는 두 의존성을 설치한 뒤 JUnit에서 전체 629건, Redis 61건, 평가 51건, V25 근거 검사 9건의 하한과 건너뛰기 0건을 검사한다. Actions의 `desk-junit` 아티팩트에서 개별 결과를 확인할 수 있다.

## 배포 경계

[공개 웹 V25.7.1](../../experiments/v25-runtime/zerogpu/README.md)의 [Render 워커 V21 경로](../../deploy/v21/README.md)에서 여섯 기능을 연결했다. 유휴 시 일부 질문에 사용하는 ZeroGPU 분기는 Python 조사와 MCP를 실행한다. 이 분기에서 Render의 Redis 작업 회수까지 실행된다고 볼 수 없다. 워커는 [11d0f80](https://github.com/sokldjs554/five-whys-agent/commit/11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb)에 고정했다. 공개 HTTP 입구와 영구 기록은 기존 Sites와 D1에 둔다. 워커에서 FastAPI의 접수 로직과 Redis Streams의 소유권 검사를 재사용한다. 인용 집계는 자동으로 실행하고 추가 모델 검토는 사용자가 선택한다.

[이전 V20.1 패키지 재구성](../../scripts/evidence/check-package.sh)은 당시 전용 커밋 4848706을 검증한다. V21 워커의 빌드 명령과 해시는 [V21 문서](../../deploy/v21/README.md)에서 확인할 수 있다.
