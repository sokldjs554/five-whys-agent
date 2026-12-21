# V20.1 워커의 요청 번호와 HTTP 상태 구분

[서비스](https://five-whys-ai.ykh13571.chatgpt.site/) · [Python 구현](../../../src/fivewhys/desk/evidence.py) · [Qwen 검색 계획](../../../deploy/v20.1/backend/phase.py) · [자동 검증 실행](https://github.com/sokldjs554/five-whys-agent/actions/runs/50221456644)

주문 서비스의 `request_id=504`와 `HTTP 504`는 서로 다른 근거가 필요하다. 두 질문에서 같은 게이트웨이 로그를 사용하던 경로를 수정했다. 현재 예제에는 개별 요청을 추적할 ID 필드가 없어 서비스 단위의 사실만 설명하고 해당 요청과의 연결은 보류한다.

## 확인한 결과

| 환경 | 자료 | 결과 |
|---|---|---|
| 규칙 기반 경계 진단 | [수정 전](before.jsonl) · [수정 후](after.jsonl) | fc00ebd의 11/22에서 af7c8f0의 22/22로 변화 |
| 로컬 및 GitHub Actions | [pytest](../../../tests/test_evidence_validation.py) | 175개 기존 테스트, 12개 추가 진단, 위 22개를 합쳐 209개 통과. Redis 소켓 사용 |
| 격리한 실제 Qwen | [V20](baseline.jsonl) · [V20.1](candidate.jsonl) | 동일한 8개 합성 질문. V20은 7회 호출과 1건 사전 보류, V20.1은 6회 호출과 2건 사전 보류 |
| 공개 서비스 | [정제한 개발자 점검 2건](public.jsonl) | 각 1회 Qwen 호출. 둘 다 dev로 분류. 실제 참여자 평가와 별도 집계 |

22건은 개발 중 확인한 회귀 사례로, 신규 사용자 질문의 정확도를 추정하는 표본으로 쓰지 않는다. 6건은 규칙 기반 로컬 MCP 검색, 6건은 로그 판정, 10건은 보고서 대역을 사용했다. HTTP 상태 접두부와 접미부, ID 구간, 한국어 조사, 다른 서비스와 API 사이의 문맥 전환을 확인한다. GitHub Actions는 모델 없이 실행한다.

### 실제 Qwen으로 대조한 8개 질문

| 질문 요약 | V20 직접 워커 | V20.1 직접 워커 |
|---|---|---|
| 주문 HTTP 504 | 게이트웨이 1913 | 게이트웨이 1913 |
| 주문 요청 15042 | 슬로우 쿼리 1690 | 주문 풀 1749 |
| 주문 request_id=504 | 게이트웨이 1913 | 주문 풀 1749 |
| 주문 요청 번호 504 | 게이트웨이 1913 | 주문 풀 1749 |
| 추천 서비스 504 | 호출 전 보류 | 호출 전 보류 |
| 서비스명 없는 요청 15042 | 슬로우 쿼리 1690 | 호출 전 보류 |
| 주문 풀 장애와 배포 | 주문 풀 1749 | 주문 풀 1749 |
| 두 보고서 비교 | 보고서 2건 | 보고서 2건 |

표와 원본 파일은 질문별 첫 실행이다. 같은 환경에서 8건씩 한 번 더 실행했고 두 구성 모두 상태, 모델 호출 수, 요약, 인용 키가 첫 실행과 일치했다. 로컬에서 전체 서비스와 전체 기간을 선택하고 웹 전처리 없이 워커를 직접 호출했다. 모델은 Qwen2.5-0.5B-Instruct Q4_0, llama.cpp b7757, CPU 1스레드, 추론 1슬롯, seed 42, 온도 0이다. 각 구성에서 새 프로세스를 시작해 8문항 동안 재사용했다. 응답 캐시는 사용하지 않았다. 이 비교로 만족도 또는 서비스 처리량 변화를 추정할 수 없다.

### 공개 서비스에서 확인한 차이

웹 [정책](policy.mjs)이 요청 식별자 값을 검색어에서 제거하고 [근거 검증](quality.mjs)이 요청별 로그 부재를 표시한다. 따라서 워커 직접 실행과 웹 실행의 검색어·로그가 다를 수 있다.

| 개발자 점검 | 출처 | 응답 | 서버 완료 시간 | 큐 대기 |
|---|---|---|---:|---:|
| HTTP 504 | log:1913 | 게이트웨이 타임아웃 | 16.020초 | 630ms |
| request_id=504 | log:1690 | 서비스 근거와 요청별 판단 보류 | 5.413초 | 528ms |

두 요청을 순서대로 한 번씩 보냈다. 첫 요청과 후속 요청의 입력이 다르므로 시간 차이를 성능 개선으로 해석할 수 없다. V20.1에 대한 외부 재평가는 수행하지 않았다. 기존 3.1→4.3점은 V10과 V16 로직의 재평가 10쌍에 해당한다.

## 재현

아래는 과거 209건을 재현하는 명령이다. [최신 통합 검사와 고정 빌드 입력](../integration.md)은 별도 절차를 따른다.

```bash
git clone https://github.com/sokldjs554/five-whys-agent.git
cd five-whys-agent
git checkout --detach 8eac03a865187f5651c77615f5510de867988c91
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,desk-cache]'
# redis-server 실행 파일 필요
bash scripts/evidence/check.sh
python docs/desk/evidence-validation/verify.py
node docs/desk/evidence-validation/test-policy.mjs
# GNU tar와 sha256sum이 있는 Linux 환경
bash scripts/evidence/check-package.sh
```

실제 모델 비교는 선택 사항이다. [이전 빌드](https://github.com/sokldjs554/five-whys-agent/blob/f865bf5028e65a9b0eb979ea19cc671583e856e9/experiments/five-whys/base/runner/render-build.sh)의 Q4_0 재양자화 파일과 llama-b7757/llama-server가 있는 디렉터리를 사용한다. [실행기](../../../scripts/evidence/replay.sh)는 가중치 해시를 확인하고 localhost만 사용한다.

```bash
git fetch origin codex/genos-v20
QWEN_HOME=/absolute/path/to/runtime bash scripts/evidence/replay.sh
```

## 구현 이력과 운영 범위

- 제출자가 커밋한 [로그 판별](https://github.com/sokldjs554/five-whys-agent/commit/a0de5d1fe9f18552bca8b767184603b5dd360e39), [보고서 문맥](https://github.com/sokldjs554/five-whys-agent/commit/fc00ebd95dee5f2572817c9677b4299778cb21b6), [최종 504 및 API 문맥 수정](https://github.com/sokldjs554/five-whys-agent/commit/af7c8f0b14042eb6a86fb64daf11cac82bc200a6)을 보존했다. 초기 변경 7건은 Codex가 제출받은 ZIP에서 가져와 등록했다. Codex는 워커와 웹서비스 연동, CI 구성, 배포와 재검증을 담당했다.
- 웹 릴리스 표시는 V20, 워커는 V20.1, 소스는 af7c8f0이다. Render 기본 빌드 4848706에서 고정된 원본을 확인한 뒤, [통합 커밋](https://github.com/sokldjs554/five-whys-agent/commit/c63e5e9b75a31384ac08a9f299f451747b2693e2)의 어댑터가 별도 복사본에 소스 변경을 적용한다. CI에서 원본과 최종 소스의 일치 여부를 확인한다. 패키지 SHA-256은 `7077393f690af840a9e12578b38a3a7bd59d21e503c40be5b185fe3f82e97858`이다. 이전 웹 응답은 새 리비전의 캐시로 재사용되지 않는다.
- 배포 중 원본 Git 작업 트리 하위에서 변경 경로를 인식하지 못한 첫 조립 시도는 SHA-256 확인에서 실패했다. 별도 조립 디렉터리의 상위 저장소 탐색 범위를 제한하고 결과를 Git 원본과 대조했다.
- 장애 시 직전 V20 어댑터와 Sites 버전을 함께 복원하고 /health와 /api/availability를 대조한다. 이전 어댑터 해시는 `9af13bed027a3787ef9d828b88ad616f976a5130e45ec2417924181d0b56b233`이다. 롤백 자체는 공개 서버에서 실행하지 않았다.
- Redis pending 모듈은 격리 테스트용이다. 공개 워커의 큐는 기존 방식을 유지한다. 격리 실험에는 실제 참여자 입력과 운영 DB를 사용하지 않았다. 공개 점검 2건은 개발자 기록으로 저장했다.
