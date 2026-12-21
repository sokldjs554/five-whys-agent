# 공개 ZeroGPU에서 첫 조사 도구 선택 검증

[데모 열기](https://huggingface.co/spaces/ghqrh/five-whys-router) · [배포 소스](https://huggingface.co/spaces/ghqrh/five-whys-router/tree/26c95c356b68606778538732fb5dcbb490aae848) · [상태 변화](results/zerogpu-runtime.jsonl) · [공개 API 응답](results/zerogpu.json) · [할당량 오류](results/zerogpu-error.txt)

**시연 방법**　예시에서 ‘최근 주문 배포 내역을 확인해 줘.’를 고르고 Submit을 누른다. JSON에서 device, qwen, retrieved, selected, basis를 확인한다. 이번 실행에서는 Qwen이 로그 조회를 골랐고, 예시 검색은 변경 이력을 골랐다. 질문에 배포라는 표현이 있어 최종 규칙이 변경 이력을 선택했다.

## 실행 환경과 범위

지원자가 공개 Gradio Space를 만들어 파일을 업로드했다. Codex는 공개 저장소의 [6개 파일](space/)과 배포 파일이 바이트 단위로 일치하는지 대조하고 외부에서 로그인 없이 /route를 호출했다. Space 상태는 BUILDING → APP_STARTING → RUNNING 순서로 관측됐다.

- 런타임의 하드웨어 식별자는 zero-a10g다. 실제 호출에서 torch.cuda.get_device_name(0)이 반환한 이름은 **NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 2g.48gb**다. 전용 GPU나 상시 할당을 의미하지 않는다.
- [앱](space/app.py)은 합성 예시 7개로 제한된다. [모델 코드](space/router.py)는 CUDA FP16에서 Qwen2.5-0.5B-Instruct로 두 지시문에 각각 한 토큰을 생성하고 다국어 MiniLM으로 개발 예시를 검색한다. 이 데모는 자료 유형을 고르는 단계까지만 실행한다. 공개 V21 워커와 운영 DB는 연결하지 않았다.
- Gradio 5.49.1과 gradio_client 1.13.3으로 [기존 네 예시](../v22/results/cpu.json)를 순서대로 한 번씩 요청했다. 최초 호출 전에 클라이언트를 생성했다. 클라이언트 시간은 submit 직전부터 result를 받을 때까지이며 네트워크와 큐 대기를 포함한다. 앱 내부 시간은 GPU 함수 진입 후 두 지시문 처리와 검색·선택을 포함한다. 두 값의 차이로 GPU 할당 시간만 분리할 수 없다.

| 합성 예시 | 클라이언트 측 | 앱 내부 | 영어 지시 Qwen | 최종 선택 |
|---|---:|---:|---|---|
| 주문 API 504 오류 로그 | 2,350.31ms | 650.49ms | 로그 조회 | 로그 조회 |
| 최근 주문 배포 | 503.58ms | 34.21ms | 로그 조회 | 변경 이력 |
| 과거 커넥션 풀 고갈 보고서 | 516.80ms | 35.31ms | 로그 조회 | 과거 보고서 |
| 게이트웨이 타임아웃 원본 로그 | 미측정 | 미측정 | 미실행 여부 불명 | ZeroGPU 비로그인 호출 한도 |

3건의 정상 응답 모두 예상한 최종 도구와 일치했다. 이 세 문항은 규칙이 최종 선택을 결정했다. 영어 지시 Qwen 자체는 1건을 맞혔다. 네 번째 호출은 AppError로 종료했고 재시도하지 않았다. 이 결과는 공개 경로의 동작 점검이다. 일반화 정확도, 지속 처리량, 사용자 만족도는 측정하지 않았다. [CPU 합성 평가](README.md), [기존 Colab T4](../v22/GPU.md), 운영 서비스의 전체 조사 시간과 각각 구분한다.

## 한 건만 재현하기

```bash
python -m pip install 'gradio_client==1.13.3'
python experiments/v23/smoke.py https://ghqrh-five-whys-router.hf.space/ --case 2 --output /tmp/fivewhys-check.jsonl
```

공유 자원이라 대기 시간과 장치 이름은 달라질 수 있다. 잔여 할당량이 없으면 충전될 때까지 기다린다. --case를 생략하면 4건을 시도한다. 첫 실행에서는 별도 측정 스크립트로 각 성공 응답과 마지막 예외를 보존했다. 그 뒤 smoke.py에 한 건 선택과 선택적 JSONL 저장을 추가했다. 출력은 새 파일만 허용하며 호출마다 기록하고 첫 실패에서 멈춘다. 재실행할 때는 파일명을 바꾼다. 회귀 테스트에서는 저장한 응답과 실제 오류를 재생해 GPU 사용량을 소모하지 않는다.
