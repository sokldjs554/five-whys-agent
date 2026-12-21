# 공개 로그에서 새 유형 판별 · 모델 서빙 실험 · 외부 평가

공개 제품은 **V21**이다. 이 디렉터리의 V22는 후속 실험을 가리킨다. 운영 워커와 평가 당시 답변은 그대로 유지했다. [제논 공고](https://genon.ninehire.site/job_posting/uIRXtx5v)는 LLM·임베딩 서빙과 Redis·Kubernetes 활용을 우대한다. 특정 GPU 또는 Azure 사용은 명시된 필수 요건에 포함되지 않는다. [기존 구현 대조표](../../scale/ha/GENOS.md)

## 1. 공개 로그 16,000행에서 처음 보는 유형 걸러내기

과거 사례가 전혀 없는 입력에도 가장 가까운 결과 하나를 반환하면 무관한 장애를 잘못 연결할 수 있다. [Loghub](https://github.com/logpai/loghub/tree/dd61d0952749ee7963bde24220d1be5ede023033) 8종을 두 묶음으로 나눴다. 시스템별 앞 1,600행만 인덱싱하고 뒤 400행에서 대소문자와 공백을 정규화한 후 색인과 중복되는 문장과 쿼리 간 중복을 제외했다. 두 묶음의 인덱스는 각각 2,339건과 2,703건이다.

[검색기](../../src/fivewhys/rag/retriever.py)의 BM25·해시 벡터 검색 결과 상위 5개를 공유한다. 단순 비교군은 숫자만 치환한 문장의 일치를 요구한다. [새 판별기](guard.py)는 색인에 있는 시스템·EventId별로 토큰 수와 HTTP 상태를 구분한다. 정규화 후 일치하거나 같은 그룹의 3개 이상 예시에서 공통으로 남는 단어와 위치가 충분히 맞을 때만 후보를 선택한다. 검색 시 쿼리의 시스템명·EventId·EventTemplate은 판별기에 전달하지 않는다. **색인에 유형 라벨이 필요한 방식**이다.

|검증 묶음과 방법|기존 유형 정답|기존 유형 오답|기존 유형 보류|신규 유형 오수락|
|---|---:|---:|---:|---:|
|BGL·Apache·Linux·Thunderbird / 첫 후보|339/340|1|0|198/198|
|숫자 치환|214/340|0|126|1/198|
|공통 위치 검증|336/340|0|4|2/198|
|HPC·Hadoop·OpenStack·Zookeeper / 첫 후보|553/561|8|0|92/92|
|숫자 치환|426/561|0|135|0/92|
|공통 위치 검증|557/561|0|4|0/92|

추가 묶음은 규칙 고정 후 평가했다. 각 묶음 3회에서 판정이 같았다. 반복을 별도 표본으로 합산하지 않았다. 판별 연산의 각 회차 중앙값은 0.0244~0.0307ms다. 첫 묶음에서 기존 유형 보류를 122건 줄인 대신 숫자 치환보다 미등록 유형 오수락이 1건 늘었다. BGL과 Linux에서 각 1건이다. 추가 묶음의 미등록 입력은 HPC 90건, Zookeeper 2건으로 편중돼 있다. 로그 유형 검색 실험이며 사용자 질의의 원인 분석 정확도로 환산할 수 없다.

[행별 판정 538건](results/reference.csv) · [추가 653건](results/extra.csv) · [집계·회차별 시간](results/loghub.json) · [입력 해시](inputs.sha256) · [실행 코드](loghub.py)

CSV에서 known은 해당 시스템·EventId가 색인에 존재하는지 나타낸다. ok는 일치, err는 오답, -는 보류다. 원문은 배포하지 않는다. 연구 재현 시 원 데이터의 이용 조건과 출처를 확인한다. [Zhu 외, Loghub](https://arxiv.org/abs/2008.06448) · [Jiang 외, Loghub-2.0](https://arxiv.org/abs/2308.10828)

```bash
# 저장소 루트에서 격리된 Python 3.12 환경 사용
python -m pip install -e '.[dev]' PyYAML
cd experiments/v22
python test_lab.py
python loghub.py "$(mktemp -d)"
python test_lab.py
```

## 2. Qwen 도구 선택과 MiniLM 임베딩

[Colab에서 열기](https://colab.research.google.com/github/sokldjs554/five-whys-agent/blob/main/experiments/v22/FiveWhys_GPU.ipynb) · [Kaggle로 가져올 파일](FiveWhys_GPU.ipynb) · [Gradio Space](zerogpu/) · [CPU 원본](results/cpu.json) · [Gradio CPU 응답](results/gradio-cpu.json)

### Colab CPU와 T4 비교

[장치별 실측표와 한계](GPU.md) · [동일 실행 원본](results/colab-t4.json) · [검산](gpu_report.py)

지원자가 Colab에서 직접 실행한 결과다. 예열 후 단건 HTTP 중앙값은 Qwen 도구 선택에서 CPU 808.541ms와 T4 40.703ms, MiniLM에서 CPU 55.795ms와 T4 9.859ms였다. CPU는 FP32, GPU는 FP16이다. Qwen의 첫 GPU 요청은 6.99초였고 첫 도구 선택은 양쪽 모두 2/4였다.

### 기존 CPU 단독 실험

아래는 별도 환경의 CPU 기록이다. Python 3.12.14, Torch 2.7.1+cpu, CPU 스레드 2개, FP32, Transformers 4.53.3이다. 각 배치 예열 1회, 이후 3회 중앙값이다. 배치 4는 요청 하나에 질문 4개를 넣는다.

|모델과 작업|배치 1 HTTP|배치 4 HTTP|
|---|---:|---:|
|Qwen2.5-0.5B-Instruct 첫 도구 한 토큰|687.872ms|1,858.169ms|
|multilingual MiniLM 384차원 정규화|35.504ms|53.358ms|

첫 도구만 고르는 단순 프롬프트는 배치 4에서 매번 로그만 선택해 2건을 맞혔다. 별도 Gradio API도 같은 오답을 냈다. [추가 탐색](routing.py)은 합성 질문 10건으로 프롬프트 4종을 비교했다. 영어 지시문 4건, 한국어 예시 5건, 대화 예시 6건, 한국어 선택지 토큰 제한 5건이 맞았다. 같은 10건을 반복 사용한 탐색이므로 독립 검증 성적으로 해석하지 않는다. [원본 출력](results/routing.json)을 보존했다. 운영 에이전트 전체의 처리 시간·답변 품질과 분리한다.

```bash
# 별도 CPU 환경에서 experiments/v22 로 이동한 뒤 실행
python -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install transformers==4.53.3 gradio==5.49.1 'huggingface-hub<1'
FW_CPU_ONLY=1 python inference.py
FW_SPACE_CPU=1 GRADIO_ANALYTICS_ENABLED=False python gradio_check.py
python routing.py
```

GPU 실험을 재현하려면 무료 GPU 할당 후 [Colab](https://research.google.com/colaboratory/faq.html) 또는 [Kaggle](https://www.kaggle.com/docs/notebooks)에서 노트북을 하나만 실행한다. 노트북 내부에서만 HTTP를 호출하고 즉시 종료한다. CPU와 GPU 4개 프로필이 들어 있는 fivewhys-inference.json을 내려받아 장치·성능·오답을 확인한다. [ZeroGPU](https://huggingface.co/docs/hub/spaces-zerogpu)는 별도 배포 대상이다. 무료 자격을 먼저 확인한다. ZeroGPU Space 배포는 미검증이다.

## 3. Azure의 서로 다른 VM에서 실행할 조건

[구독·비용 확인과 재현 절차](azure/) · [읽기 전용 점검](azure/preflight.sh) · [실행 검증기](azure/proof.py). 실계정에서 리소스를 만들지 않았다. [이전 Kind의 실행 결과](../../scale/ha/RUNS.md)는 동일 호스트다.

## 4. V21 신규 외부 평가

[참여 링크](https://five-whys-ai.ykh13571.chatgpt.site/participate?wave=21b) · [배포한 변경분과 테스트](wave.diff) · [서비스 상태](https://five-whys-ai.ykh13571.chatgpt.site/api/availability)

공개 Sites 웹 소스는 20eb839에서 c73e97a로 갱신했다. 변경분은 해당 비공개 웹 소스의 네 파일에 대한 diff다. 기존 참여자를 소급 분류하지 않는다. 신규 참여에 동의하면 W로 시작하는 7일간의 브라우저 코드가 발급된다. 이전 참여가 활성 상태라면 스스로 종료한 뒤 새 참여에 동의한다. 별도의 동시 접속 실험은 기존 경로를 쓴다.

관리자 **외부 트래픽 관측 → 외부 평가 → V21 신규 평가**에서 한국 시간 기준 오늘·7일·30일을 선택한다. 발급은 기간 중 새로 만든 코드 수, 활성은 기간 내 질문한 코드 수다. 코드별 평균 만족도는 평점이 있는 코드별 평균의 산술평균이다. 한 사람이 여러 코드를 받을 수 있으므로 사람 수로 해석하지 않는다. 아래 기존 통합 통계에는 이전 외부 평가도 포함된다.

로컬 DB에서 동의, 중복 참여, 테스트 제외, 기존 평점 보존, 복수 평가의 가중치를 검증했다. 공개 환경에서는 안내 페이지와 자바스크립트, 세션 조회 및 관리자 인증 차단만 확인했다. 운영에 합성 평가를 남기지 않았다. 신규 만족도는 수집 후에만 보고한다.
