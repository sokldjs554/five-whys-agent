# 무료 서버가 잠든 뒤 첫 조사

[공개 서비스](https://five-whys-ai.ykh13571.chatgpt.site/) · [웹 빌드 확인](https://five-whys-ai.ykh13571.chatgpt.site/api/availability) · [서버 시각과 컨테이너 측정값](idle/metrics.json) · [기존 장기 지연 사례](public.json)

## 공개 경로에서 확인한 현상

같은 주문 장애 유형을 개발자 테스트로 구분했다. 각 조건은 1회이며 외부 사용자 만족도나 장기 분포에 포함하지 않는다. 시간은 DB에서 작업을 생성하고 완료한 시각의 차이다.

| 웹 빌드와 조건 | 대기 | 워커 처리 | 합계 | Qwen 호출 |
|---|---:|---:|---:|---:|
| V25.4 · Render 복귀 | 40.240초 | 32.036초 | 72.276초 | 1 |
| V25.4 · Render 준비 상태 | 0.858초 | 2.554초 | 3.412초 | 1 |
| V25.6 · 유휴 중 저장 근거 대조 | 해당 없음 | 해당 없음 | 5.450초 | 0 |
| V25.6 · 워커 응답 확인 후 별도 첫 추론 | 1.032초 | 19.211초 | 20.243초 | 1 |
| V25.6 · 다음 추론 | 0.659초 | 1.764초 | 2.423초 | 1 |

복귀 중 상태 확인 요청에서 HTTP 502가 두 차례 발생했다. 클라이언트는 52초에 관찰을 중단했다. 이후 서버 기록에서 수동 재배포 없이 작업을 한 번만 가져가 완료한 것을 확인했다. 대기와 처리 양쪽에서 지연이 발생했다. 대기 전부를 호스팅 기동 시간으로, 처리 전부를 모델 추론 시간으로 볼 수 없다.

V25.6에서 16분 이상 요청을 보내지 않은 뒤 최근 100초간 워커 응답이 없는 것을 확인했다. 깨우기 요청이 기한을 넘겨 저장 근거를 대조했다. API 관찰자가 결과를 읽기까지는 6.42초가 걸렸다. 이어서 워커 응답이 확인된 후 별도 요청 두 건으로 실시간 경로를 검사했다. 세 건 모두 5단계 설명과 같은 인용 키 7개가 있었다. 처음 5.45초 안에 새 모델이 답한 것은 아니다. 20.243초는 별개 작업의 소요 시간으로 유휴 해제 시간을 포함하지 않으며 15초 목표를 초과했다.

Hugging Face 무료 계정에서 신규 Docker Space 생성이 제한되어 연결하지 않았다. 아래 Docker 실측은 GitHub Actions에서 실행했다.

## 공개 웹 V25.6의 처리 순서

1. 최근 100초 이내에 Render 워커가 응답했으면 기존 경로를 우선한다. 일반 조사 중 서비스, 기간, 질의 의도가 지원 범위에 해당할 때만 대체 경로를 허용한다.
2. 대체 서버 주소를 설정한 환경에서만 워커가 응답하지 않을 때 먼저 CPU 서버를 호출한다. [7개 유형](../../deploy/cpu-space/menu.json)의 식별자만 전송한다. 원본 질문, 작업 키, 방문자 정보, 인증 정보는 보내지 않는다. 모델 및 소스 버전, 조사 계획, 인용과 답변이 고정 자료에 일치해야 한다. 요청 제한이나 불일치가 발생하면 작업 소유권을 반환한다.
3. Render가 요청을 확인하지 못하고 워커 응답도 없으면 저장된 예제 자료를 질문에 맞춰 다시 대조한다. 백그라운드 요청이 끊긴 경우에도 8초 이상 미배정인 작업을 소유자가 조회하면 다시 확인한다. 8초는 확인 조건이며 응답 시간 보장이 아니다. 워커가 이미 가져간 작업은 덮어쓰지 않는다.
4. 화면에 새 모델을 호출했는지 표시한다. 저장 자료 경로는 호출 수 0으로 기록하고 신규 평가 통계에서 제외한다. 명시적인 실시간 재조사, 시간 필터, 식별자가 필요한 질문 등은 이 경로로 대체하지 않는다.

설정 해제 시 CPU 경로를 건너뛴다. 기존 DB와 Render 워커를 그대로 사용한다. 주기적인 깨우기 요청은 없다. 웹 소스는 별도 Sites 저장소의 `3082289`다. 이 GitHub 저장소에는 [대체 경로의 검증 코드](idle/rescue.mjs)와 재현용 합성 데이터만 수록했다.

## 별도 CPU 컨테이너에서 검증한 범위

[실행 로그](https://github.com/sokldjs554/five-whys-agent/actions/runs/51302841966) · [컨테이너 정의](../../deploy/cpu-space/Dockerfile) · [빌드 및 재시작 검사](../../deploy/cpu-space/smoke.sh)

Ubuntu 24.04 GitHub Actions에서 Docker에 CPU 2개, 메모리 2 GiB 상한을 적용했다. V21의 Qwen2.5-0.5B-Instruct Q4_0과 MCP를 사용했다. 첫 프로세스에서 7회, 재시작 후 7회 실제 추론했다. 두 프로세스에서 7개 유형 모두 답변과 인용이 일치했다. 준비 확인 후 첫 요청은 1.244초와 1.241초, 이후 12회는 0.488~0.663초였다. 이미지 빌드와 컨테이너 준비 대기는 빠져 있다. 이 수치로 무료 호스팅 유휴 복귀가 15초 이내라고 판단할 수 없다.

[첫 검사 실패](https://github.com/sokldjs554/five-whys-agent/actions/runs/51302341128)는 재시작 후 바뀐 Docker 호스트 포트를 검사기가 재조회하지 않아 발생했다. 매번 포트를 확인하고 준비 상태를 확인한 뒤 검사하도록 수정했다.

별도로 [84문항](idle/check.mjs)을 고정된 합성 자료로 재평가했다. 기존 세 세트 52개, 신규 20개, 추가 12개 모두 기존 판정 기준을 통과했다. 사전 보류 34개와 근거 대조 50개로 나뉜다. 대조한 50개에서 요약, 본문, 인용, 추가 안내와 부분 답변 여부를 확인했다. 재생 단계에서 모델 호출은 0회다. 새로운 도메인이나 참여자 평가로 일반화할 수 없다.

## 재현

전체 이력이 있는 저장소에서 프로젝트 Python 환경을 활성화한다. Node.js와 Docker가 필요하다. 첫 명령은 합성 자료를 재생한다. 두 번째는 로컬에서 모델을 구동한다. 서비스 주소나 운영 키가 필요 없다.

```bash
bash experiments/v25-runtime/idle/replay.sh
export RUNNER_TEMP="$(mktemp -d)"
bash deploy/cpu-space/smoke.sh
bash experiments/v25-runtime/idle/replay.sh "$RUNNER_TEMP/rep-2"
```

## 무료 호스팅 비교

| 후보 | 확인한 제약과 판단 |
|---|---|
| [Render Free](https://render.com/docs/free) | 15분 동안 수신 요청이 없으면 중지될 수 있다. 기존 조사와 데이터 저장 경로는 유지한다. |
| [Hugging Face CPU Basic](https://huggingface.co/docs/hub/spaces-gpus) | CPU Basic은 시간당 하드웨어 요금이 0원이다. [신규 Docker Space는 개인 PRO 이상 필요](https://huggingface.co/docs/hub/spaces-overview). 무료 배포 대상에서 제외했다. |
| [Koyeb Free](https://www.koyeb.com/docs/reference/instances) | 0.1 vCPU, 512 MB, 무수신 1시간 후 중지. 제공사가 운영 용도로 권장하지 않는다. |
| [Railway Free](https://docs.railway.com/reference/pricing/plans) | 서비스당 0.5 GB, 1 vCPU 상한과 월 사용량 제한이 있다. |
| [Cloud Run](https://cloud.google.com/run/pricing) | 무료 사용량을 넘으면 과금될 수 있다. 결제 연결을 진행하지 않았다. |
| [Fly.io](https://fly.io/docs/about/free-trial/) | 카드 없는 초기 크레디트의 유효 기간과 머신 실행 제한이 있다. |
| [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) | 가용 용량 및 유휴 인스턴스 회수 제약이 있으며 사용 가능한 계정이 없었다. |
| [Workers AI](https://developers.cloudflare.com/workers-ai/platform/pricing/) | 일일 무료 한도가 있고 동일한 llama.cpp 모델 파일과 MCP 프로세스를 그대로 배포하는 방식과 다르다. |

문서 조건과 직접 측정 결과를 구분했다. 위 후보 전체를 배포해 비교하지 않았다.

## 초기 Gradio 로컬 실험

후속 [V25.7.1에서 공개 서비스 연결과 GPU 검증](zerogpu/README.md)을 완료한 세 유형과 실패 사례를 확인할 수 있다. 아래는 처음 배포하기 전 실험 기록이다.

[공식 조건](https://huggingface.co/docs/hub/spaces-zerogpu)에 따르면 이메일을 인증하고 가입한 지 30일이 지난 정상 개인 계정은 무료로 ZeroGPU Space를 최대 2개 운영할 수 있다. 일일 할당량과 대기열이 있다. [업로드할 파일 세 개](../../deploy/gradio-space)와 [ZIP](../../deploy/five-whys-zerogpu.zip)을 제공한다. 압축을 풀고 Gradio Space 루트에 README.md, app.py, requirements.txt를 함께 올린다. 키나 운영 DB는 필요 없다.

로컬에서 Gradio 5.49.1, Transformers 4.53.3, PyTorch 2.7.1 CPU, Python 3.12로 HTTP 조사 7건을 각각 1회 실행했다. ZeroGPU용 설정은 PyTorch 2.8.0이며 이 실험 당시에는 실제 GPU 배포와 응답 시간을 측정하지 않았다. 모델은 Qwen2.5-0.5B-Instruct이다. 기존 llama.cpp Q4_0과 가중치 정밀도 및 추론 엔진이 다르다. 세 글자의 조사 계획을 제약 디코딩하며 고정된 V21 코드에서 MCP 호출과 인용 검증을 수행한다.

7건 모두 verified였다. 5건은 도구 계획과 답변, 인용이 같았다. demo1과 demo2에서는 기존 게이트웨이 로그 1913 대신 느린 SQL 로그 1690을 조회했다. 이 7건의 출력을 재사용한 84문항은 기존 검사 기준을 통과했지만 2문항에서 본문과 인용이 달랐다. 자동 판정 통과만으로 기존과 동일하다고 볼 수 없다. 운영 서버는 그대로 유지했다.
