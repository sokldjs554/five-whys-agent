## 격리 실험에서 조사 계획 재사용

[기존 52문항](../v25/README.md)을 3회씩 순차 실행했다. 156건 중 조건별로 범위 단계에서 끝난 66건은 워커 분모에서 제외했다. 매 데이터 세트·반복·구성마다 로컬 모델과 Redis를 새로 시작했다. 실행 순서를 2회차에 바꿨다. 모델 준비와 도구 호출을 포함하는 Python hosted.process 경과 시간이다. 공개 사이트의 대기, 웹 처리, 네트워크 및 프로세스 import는 포함하지 않는다.

| 워커 90건씩 | 기존 | 계획 재사용 실험 |
|---|---:|---:|
| Qwen HTTP 추론 호출 | 90 | 36 |
| 계획 재사용 | 0 | 54 |
| 검증된 도구 호출 | 267 | 267 |
| 평균 | 939.48 ms | 647.75 ms |
| p50 | 641.49 ms | 59.90 ms |
| p95 | 3797.15 ms | 3813.10 ms |

[원자료](trials.jsonl) · [대조 코드](measure.mjs) · [워커 변경](plan.patch) · [만료 및 허용 검사](plans.py)

[추가 20문항](fresh.jsonl)에서도 두 구성의 최종 상태, 요약, 항목과 참조, 출처, 후속 안내, 부분 답변 여부가 같았다. 수정 전 같은 세 문항에 모두 실패했다. 계획 재사용으로는 품질 오류를 고칠 수 없었다. 이 추가 비교에서 호출 수는 45 → 21회, 도구 호출은 각각 132회였다.

한 슬롯에 [기존 첫 12문항](burst.jsonl)이 이미 대기한다고 놓고 3회 측정했다. 각 회의 실제 처리 시간을 순서대로 누적한 마지막 작업까지의 합은 기존 9.60 / 8.96 / 9.33초, 후보 5.10 / 5.26 / 5.57초였다. 계산한 36건의 누적 완료 p95는 9.33 → 5.52초였다. 실제 HTTP 동시 요청을 끝까지 측정한 지표가 아니다.

- 세 가지 고정된 공개 검색 문구만 대상이다. 버전, 요청 전문과 모델 매개변수가 같은 경우 검증된 모델의 세 글자 선택값과 모델명만 최대 300초간 프로세스에 유지한다. 사용자의 자유 문장은 저장 대상에서 제외한다. MCP 도구와 검증을 다시 실행한다.
- **미배포**. 반복 표현이 많은 합성 세트의 평균이 31% 단축됐지만 p95가 줄지 않았다. 첫 로딩 및 호스팅 장애에는 효과가 없다. 실제 도구 선택 평가에서 새 모델 호출을 재사용과 혼동하지 않도록 운영 워커는 바꾸지 않았다.
- 별도 [접수 실험](admit.jsonl)은 V25.2 Sites 빌드를 로컬 Node 24의 메모리 SQLite에서 호출했다. 1,000건을 Promise.all로 3회씩 제출했다. 소비자는 없고 외부 통신은 차단했다. 전부 조사일 때 12건 접수, 988건 큐 상한 429였다. 절반을 저장 사례 읽기로 바꾸면 조회 500건, 조사 12건 접수, 488건 거절이었다. 읽기만 1,000건은 작업 생성이 0건이었다. 저장 사례 조회를 새 조사 완료로 세지 않는다. [실험 코드](admit.mjs)는 별도 Sites 소스의 scripts/ 및 빌드와 스키마를 필요로 한다.

## 재현과 원본

Linux CPU, Python 3.12, Node 24, Redis 7.2, llama.cpp b7757, 단일 추론 슬롯. [모델과 V21 런타임](../../deploy/v21/README.md)의 weights.gguf 체크섬을 검사한다. 전체 Git 이력과 로컬 런타임이 필요하다. 공개 DB와 인증 정보는 사용하지 않는다.

```bash
python -m pip install -e '.[dev,desk-cache]' fastapi httpx
python -m pytest -q tests/test_v25_scope.py tests/test_v25_grounding.py
cd experiments/v25-runtime
python scope.py
python check.py
python summary.py trials.jsonl
python summary.py burst.jsonl --burst
export QWEN_HOME=/absolute/path/to/runtime
bash replay.sh
bash replay.sh --burst
bash replay.sh --fresh
bash replay.sh --scope
```

각 실행의 첫 줄에 일회용 출력 경로가 표시된다. 마지막 두 실행의 경로를 사용해 `python scope.py SCOPE_DIR FRESH_DIR`를 실행하면 SCOPE_DIR에 scope.json이 생성된다. 질문과 판정 코드 해시, 각 반복의 문항 수와 결과가 일치하는지 검사한다. 워커 HTTP 호출을 직접 집계했다. 원자료의 scope가 true이면 웹 보류 경로이며 ms는 이미 계산된 결과를 전달하는 시간뿐이다. 초기 비교 스크립트에서 JSON 직렬화 시 생략되는 선택 필드를 차이로 판정해 양쪽 모두 같은 직렬화를 거쳐 대조하도록 수정했다.
