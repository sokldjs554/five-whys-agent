# Five Whys AI · V16 성능 실험과 V17 익명 재평가

**[후속 검증](validation/) · [실제 재평가 집계](validation/PAIRED.md) · [검색 비교](validation/SEARCH.md) · [9개 부하 구성](validation/LOAD.md)**

아래는 최초 검증 시점의 안내다. 후속 검증에는 익명화한 분석과 합성 시험 원본을 추가했다.

**[실험 결과와 그래프](results/REPORT.md) · [실행 원본 ZIP](results/raw/) · [전체 실행별 CSV](results/all-cases.csv)**

V16의 응답 흐름을 고정하고, V17 웹 화면과 별도 실험용 큐를 분리했다. 이 폴더에는 참여자 질문, 평가, 비공개 키, 운영 DB와 호스팅 매니페스트가 없다.

| 구분 | 커밋 |
|---|---|
| 원본 에이전트 | `77d2a25c4d12b8cb2cd997f44533663b84a5e38a` |
| Sites V16 기준선 | `d6bc268a4ada698010d67f06b64853a441671c77` |
| Sites V17 웹 배포 | `02afda82f56ad0b4baca5d1035a5b41fadd2854d` |

## 재평가

[관리자 화면](https://five-whys-ai.ykh13571.chatgpt.site/#dashboard)에서 기존 참여자 재평가를 열고 본인 확인을 끝낸 질문만 연결한다. 참여자별 링크는 소지자가 그 질문과 재평가를 조회·수정할 수 있는 비밀이다. 개인별로 전달한다. 분실하면 코드를 재발급한다. [공통 화면](https://five-whys-ai.ykh13571.chatgpt.site/recheck)과 해당 코드만 전달해도 된다.

- 초기에 10개 모두 미연결이다. 방문 ID에 기반한 자동 배정을 하지 않는다. 이미 조사를 시작한 연결은 바꿀 수 없다.
- URL fragment의 코드는 페이지 로드 시 제거한다. 쿠키 없이 HTTPS POST 본문에 전송한다. 확인한 질문에 대해서만 기존 V16 판정을 재실행한다. 참여자 응답에 기존 별점, 의견, 원본 ID를 넣지 않는다.
- 같은 요청과 같은 내용을 반복하면 최신 이력이 유지된다. 다른 내용의 수정은 새 행으로 저장한다. 오래된 화면에서의 덮어쓰기는 막는다. 원본이 존재하고 재평가가 제출된 동일 질문 쌍의 최초 만족도와 최신 재평가를 대조한다.
- 이름과 연락처를 받지 않는다. 링크 유출에는 재발급이 필요하다. 서버가 코드를 가진 사람이 원래 질문자였는지 독립 검증할 수 없으므로 관리자 확인이 중요하다.
- `site/`에는 V17 UI와 재평가 API가 있다. `base/`에는 V16 worker, 마이그레이션과 Qwen 경로를 담았다. `bash site/test.sh`는 로컬 임시 DB로 테스트하며 운영 서비스에 연결하지 않는다. GitHub에 호스팅 소유자용 아카이브나 호스팅 설정은 올리지 않는다.

## 부하 실험 재현

Linux x86_64, Python 3.12, Node 24, curl, git, bash, taskset이 필요하다. 저장소 루트에서 아래 순서로 실행한다. 원본 커밋이 로컬에 있어야 한다. 준비 단계에서 공개 모델과 의존성을 내려받는다. GPU나 외부 API 키는 필요하지 않다.

```bash
cd experiments/five-whys
bash prepare.sh
bash run.sh trial
bash run.sh soak >soak.log 2>&1 &
soak_pid=$!
bash run.sh matrix >matrix.log 2>&1
bash run.sh verify >verify.log 2>&1
bash run.sh expanded
bash run.sh fenced
bash run.sh repeat
bash run.sh drain
wait "$soak_pid"
node site/scripts/recheck-qwen.mjs
python3 analyze.py runs my-results --verify
python3 charts.py my-results
```

- 시나리오는 일반 주문 504와 커넥션 풀·캐시 보고서 비교를 교대로 실행한다. 실제 추론은 새 세션과 refresh를 사용한다. 매 조건 시작 시 인메모리 SQLite를 초기화하고 프로세스와 모델은 구성 내에서 재사용한다. V16 `assess`, `reconcile`, 실제 hosted.process, MCP, llama.cpp가 실행된다.
- `lab/`은 A~E와 지속 시험에 사용한다. 워커 수와 슬롯을 독립 제어하는 실험 어댑터다. 운영의 스레드 대신 독립 소비자 프로세스가 모델 서버 하나를 공유한다. E의 실행 중 작업 제한은 4로, D·E의 추론 슬롯은 4로 실험에서만 늘린다. C가 운영과 가장 가까운 슬롯 구성이다. 공개 호스트의 속도를 추정하는 실험이 아니다.
- Locust HttpUser가 동시 요청을 생성한다. /done은 테스트 어댑터가 20ms 주기로 완료 여부를 기다렸다가 실제 결과 API를 한 번 호출한다. 429는 완료량이나 성공 응답시간에 넣지 않는다. 실제 입력 시간·결과·오류를 전부 기록한다.
- 캐시는 검증된 첫 504 답변을 각 테스트 세션에 95초 전 이력으로 주입한다. 워밍 비용은 제외한다. 즉시 보류는 추천 모델 질문에 인용과 모델 호출이 없는지 확인한다. 각 구성에서 1·5·10·20·50·100 요청을 유형별 3번씩 보낸다. 동일 도착률은 각 12건, 초당 1·2·4건이다.
- `tuned/`는 Redis 블로킹 알림, 대기열 상한, 초기화, 추가 도착률, 워커 장애 주입용 복제본이다. Redis는 Unix 소켓의 RPUSH/BLPOP으로 알리고 원자적인 소유권과 재시도는 SQLite 레코드를 사용한다. Redis가 끊기면 DB로 돌아간다. 임의 중단은 테스트 소비자가 작업 획득 후 종료하는 방법을 쓴다. 실험 감독 프로세스가 재시작한다.
- 부하는 루프백에만 보낸다. 실험 중 외부 서버에 요청을 보내지 않는다. 실험을 다시 시작할 때는 기존 runs 디렉터리를 다른 이름으로 보관한다. CPU 번호는 호스트의 사용 가능 CPU에 맞춘다. 지속 시험은 4번, 비교 시험은 0~3번 CPU를 사용한다. 메모리와 CPU 쿼터는 호스트에서 공유한다.
- 모델 가중치는 Qwen2.5-0.5B-Instruct GGUF를 pure Q4_0으로 다시 양자화한다. 측정한 SHA-256은 `5a3e55e478d84d87206309d9ef1da860a383495b9eccc627b991b63d6fe916fa`이다. llama.cpp b7757, 온도 0, 시드 42이며 데이터는 db_pool_exhaustion 예제다.


## 원본에서 결과표 다시 만들기

아래 명령은 Python 3.12와 sha256sum만 사용한다. 측정 데이터가 포함된 브랜치에서 실행한다. 원본 확인만 할 때는 모델과 Node 설치가 필요 없다.

```bash
cd experiments/five-whys
(cd results/raw && sha256sum -c SHA256SUMS)
mkdir replay
for archive in results/raw/*.zip; do python3 -m zipfile -e "$archive" replay; done
python3 analyze.py replay/runs replay/results --verify
python3 charts.py replay/results
diff results/arrival.csv replay/results/arrival.csv
```

- 최초 실행의 잘못된 캐시 준비 자료는 `trial1`, 수정 후 확인은 `trial2`다. 새 환경에서 `trial`은 수정된 코드로 `smoke`만 만든다. 새 부하 실험을 실행할 때도 최초 오류를 되살릴 필요는 없다. `pack.py`는 이미 수집된 파일 보존용이며 재측정에 필요하지 않다.
- 일반 비교와 지속 시험은 각각 CPU 0~3과 CPU 4에 고정했다. 위 재현 명령은 충돌을 피하기 위해 보조 시험을 순차 실행한다. 실제 측정에서 `expanded`와 `fenced`는 첫 240초 회수 대기 중, `repeat`는 추가 시험과 일부 겹쳤다. 시각은 각 summary의 t0와 engine의 t에 유닉스 초 단위로 저장했다. 공유 환경의 절대 속도는 달라질 수 있다.
- 외부 접속을 받지 않는 실험 전용 코드다. Python 소비자, Node SQLite 어댑터, llama.cpp 서버는 모두 127.0.0.1만 사용한다. Redis 6.2.14는 TCP를 열지 않는다. Unix 소켓 경로 제한을 위해 짧은 로컬 경로를 쓴다. CPU 0~4에 접근 가능해야 하고 포트 19620~19621, 19630~19631, 19700~19701, 19720~19721, 19740~19741, 19760~19761, 19770~19771, 19790, 19795가 비어 있어야 한다.
- `node site/scripts/recheck-qwen.mjs`는 재평가 경로만 V17로 교체해 기존 Qwen 워커와의 연동을 확인한다. 이때도 로컬 가상 원본과 별도의 메모리 DB를 사용한다. `bash site/test.sh`는 UI와 서버 권한·중복·수정 검사를 실행한다.
- [재평가 관리자 안내](ADMIN.md)를 참고한다. 실험 결과에는 운영 재평가와 이름, 비밀 코드, 실제 응답을 포함하지 않았다.
