# 도구 선택과 배포 검증 · V23 실험

[신규 외부 평가와 기존 10쌍 검산](STUDY.md) · [가상머신 3대의 K3s](K3S.md) · [CPU 측정 원본](results) · [Colab에서 열기](https://colab.research.google.com/github/sokldjs554/five-whys-agent/blob/main/experiments/v23/FiveWhys_Routing_GPU.ipynb)

공개 서비스는 V21이다. 이 실험에서는 한 문장을 보고 첫 번째로 확인할 자료를 로그, 변경 이력, 과거 보고서 중 하나로 고른다. 실제 도구 실행, 전체 조사 답변, 만족도를 이 정확도로 대체할 수 없다. 모델 가중치는 변경하지 않았다.

## 한국어 도구 선택

[개발 30개와 본 평가 90개](cases.tsv) 및 [추가 45개](fresh.tsv)는 합성 질문이다. 클래스별 동일 건수로 구성했다. [평가 기준](PROTOCOL.md)과 [추가 검증 기준](SECOND.md), 실행 전 고정한 입력의 체크섬을 함께 제공한다. 두 평가는 각각 3회 실행했고 각 방식의 정답 수가 매회 같았다. 표본 수는 반복을 곱하지 않았다. 작성자가 만든 문장과 정답을 사용했으며 독립 평가자가 외부 사례를 채점하는 절차는 거치지 않았다.

| 첫 도구 선택 방식 | 본 평가 90개 | 추가 45개 |
|---|---:|---:|
| Qwen 영어 지시, 첫 토큰 | 35 (38.9%) | 17 (37.8%) |
| 영어 지시, 세 후보로 제한 | 35 | 17 |
| Qwen 한국어 설명, 세 후보로 제한 | 40 (44.4%) | 23 (51.1%) |
| MiniLM 유사 예시 | 65 | 25 |
| 영어 점수와 검색 결합 | 64 | 28 |
| 한국어 점수와 검색 결합 | 66 | 28 |
| 명시한 자료 유형 규칙만 사용 | 56 | 26 |
| **규칙 우선, 나머지 한국어 Qwen 20% + MiniLM 80%** | **82 (91.1%)** | **35 (77.8%)** |
| 추가 비교로 규칙 우선, 나머지 MiniLM | 82 | 35 |
| 개발 30건으로 Qwen 은닉층에 릿지 분류기 학습 | 미실행 | 21 |
| 규칙 우선, 나머지 릿지 분류기 | 미실행 | 34 |

- [혼동행렬](results/summary.json)에서 기존 방식은 정답이 변경 이력인 30개 중 24개, 과거 보고서인 30개 중 24개를 로그로 잘못 보냈다. 세 후보로 출력을 제한하는 것만으로는 효과가 없었다.
- [결합 방식](space/router.py)은 자료가 명시된 60개에 규칙을 적용했다. 나머지는 유형별 가까운 개발 예시 3개의 코사인 유사도 평균과 한국어 지시의 후보 로짓을 각각 최솟값과 최댓값으로 정규화하고 결합했다. 본 평가의 로그·변경·보고서 정답 수는 25·28·29다. 원래 틀린 52건을 고쳤고 맞던 5건을 틀렸다.
- 오답은 cases.tsv의 34, 46, 49, 55, 58, 64, 78, 97행이다. 배포 직후의 WARN 기록을 배포 조회로, 메시지 처리기의 버전 변경을 로그 조회로 보냈다. 요청한 자료와 문장 배경을 더 정확히 구분해야 한다. 새 표본에서는 결합 방식도 10개를 틀렸다.
- [기존 Colab 4문항](../v22/GPU.md)은 별도 CPU 회귀에서 2/4 → 4/4였다. 4개 모두 규칙이 결정했다. 규칙과 MiniLM만 쓰는 방식도 두 평가의 정답 수가 같았다. 첫 단계의 경량 후보로 이를 우선 검토한다. 두 방식의 지연이나 실제 사용자 선호는 비교하지 않았다.
- CPU 환경은 PyTorch 2.7.1+cpu, Transformers 4.53.3, FP32, 세 스레드, 배치 10이다. 90개와 기존 4개를 한 번에 평가하는 데 91.140, 101.798, 96.692초 걸렸다. 모델 로딩은 제외했으며 첫 회에 예시 색인을 만들었다. 두 지시와 임베딩을 한 실행에서 측정한 시간이다. 이 수치로 실서비스 지연이나 GPU 성능을 추정하지 않는다.

## 별도 지시문 비교

Qwen 자체의 개선 폭을 확인하려고 [세 번째 표본 45개](challenge.tsv)를 추가했다. [선정 기준](CHALLENGE.md)에 따라 한국어·영어·중국어로 도구별 용도를 설명한 지시문을 개발 30개로 비교했다. [개발 문항 정답 수](results/prompts.jsonl)는 각 16·17·12개로, 영어 설명을 선택했다. 원래 모델에는 영어 도구 이름만 제공했다. 언어 외에 설명 내용도 달라 언어 자체의 효과로 볼 수 없다.

| 방식 | 로그 / 15 | 변경 / 15 | 보고서 / 15 | 전체 / 45 |
|---|---:|---:|---:|---:|
| 기존 Qwen | 13 | 2 | 1 | 16 |
| 기존 한국어 설명 | 6 | 5 | 7 | 18 |
| 새 영어 설명과 후보 제한 | 12 | 0 | 12 | 24 |
| 규칙 우선과 MiniLM | 9 | 12 | 14 | 35 |
| 규칙 우선과 한국어 Qwen + MiniLM | 11 | 12 | 13 | 36 |

새 설명은 전체 정답 수가 늘었지만 변경 이력 15개를 전부 놓쳤다. 따라서 이 지시문은 채택하지 않았다. 기존 결합 방식은 이 세트에서 규칙과 MiniLM보다 1개 더 맞혔다. 세 표본에서 Qwen을 추가할 이점은 제한적이었다. 운영 변경은 보류했다. 세 번째 표본도 세 번 반복해 같은 정답 수를 얻었다. CPU에서만 측정했고 Colab 재현 범위에서 제외된다.

## 검산과 재현

저장소 루트에서 실행한다. 원본 보존을 위해 모델 재실행은 임시 복사본에서 한다.

```bash
python -m pytest -q tests/test_v23.py
cd experiments/v23
sha256sum -c frozen.sha256
sha256sum -c second.sha256
sha256sum -c challenge.sha256
python audit.py
python verify.py
python feedback.py
```

macOS에서는 sha256sum 대신 shasum -a 256을 쓴다. [개발 초기 측정](results/dev-initial.json)은 한국어 지시 추가 전 결과다. 본 평가와 추가 실험 원본은 각각 test-cpu와 fresh로 시작한다.

```bash
# experiments/v23, Python 3.12
scratch=$(mktemp -d)
mkdir -p "$scratch/v22/results"
cp ../v22/results/cpu.json "$scratch/v22/results/"
cp -R . "$scratch/v23"
cd "$scratch/v23"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install torch==2.7.1 transformers==4.53.3 'huggingface-hub>=0.34,<1' gradio==5.49.1
python evaluate.py dev
python evaluate.py test
python probe.py
python challenge.py --screen
python audit.py
python verify.py
python smoke.py
```

### Colab 또는 Kaggle 무료 GPU

[노트북](FiveWhys_Routing_GPU.ipynb)에 합성 질문과 모델 코드를 포함했다. Colab에서는 런타임 유형 변경에서 무료 GPU를 선택한다. Kaggle에서는 노트북을 가져와 GPU와 인터넷을 켠다. GPU 할당에 실패하면 중단한다. 전체 실행 후 파일 패널에서 **fivewhys-routing-gpu.json**을 저장해 아래 명령으로 검산한다. 별도 토큰, 터널, 유료 런타임이 필요 없다.

```bash
python experiments/v23/verify.py --gpu /path/to/fivewhys-routing-gpu.json
```

GPU판은 두 평가의 기본 방식을 FP16으로 재실행한다. 릿지와 기존 4문항은 제외한다. 검산은 파일의 입력 해시·순서·반복·예측·집계 일관성을 확인한다. 장치 실재를 인증하지는 않는다. 새 노트북은 형식 및 구문 검사, CPU 대체 경로에서 두 표본씩 확인했다. 이 노트북의 GPU 결과는 아직 없다.

### Hugging Face ZeroGPU 공개 시연

[데모 실행](https://huggingface.co/spaces/ghqrh/five-whys-router) · [실행 환경과 응답, 오류 및 단건 재현](ZEROGPU.md)

1. [계정을 생성](https://huggingface.co/join)하고 이메일을 인증한다. [공식 조건](https://huggingface.co/docs/hub/spaces-zerogpu)에 따라 정상 상태의 개인 계정이 가입 후 30일을 넘기면 무료 ZeroGPU Space를 2개까지 호스팅할 수 있다. 생성 화면에서 무료 여부를 다시 확인한다.
2. [새 Space](https://huggingface.co/new-space)에서 five-whys-router, Gradio, Blank, Public, 무료 ZeroGPU를 선택한다. 무료 선택이 없으면 중단한다.
3. [배포 ZIP](https://codeload.github.com/sokldjs554/five-whys-agent/zip/refs/heads/space-v23)을 풀고 Files → Add file → Upload files에서 내부의 파일 6개만 루트에 올린다. 초기 README는 패키지의 README로 교체한다. 운영 키나 질문 원문은 필요 없다.
4. Running 상태에서 예시를 골라 실행한다. 응답의 device에 GPU 이름이 표시되는지 확인한다. 로컬에서 아래 명령으로 예시 한 건을 확인할 수 있다.

```bash
cd experiments/v23
python -m pip install 'gradio_client==1.13.3'
python smoke.py USERNAME/five-whys-router --case 2
```

[Gradio 앱](space/app.py)은 합성 예시 7종으로 제한되며 실제 서비스 DB에 접근하지 않는다. [로컬 CPU HTTP 검사 4건](results/gradio-cpu.json)을 통과했다. ZeroGPU 공개 경로에서 GPU 응답 3건과 비로그인 호출 한도 오류 1건을 확인했다. [기존 T4 실측](../v22/GPU.md)과 구분한다.
