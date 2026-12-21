# 색인 비용과 임베딩 서버 장애 검증

[공개 V21 기록](../../../deploy/v21/README.md) · [비교 기준 aedfa7f](https://github.com/sokldjs554/five-whys-agent/tree/aedfa7f310888ed3ab79bfe83bb3ca95958ec4c8) · [공고 항목별 근거](../../../scale/ha/GENOS.md)

아래 두 실험은 공개 서비스와 분리했다. 대량 벡터 실험에는 생성한 수치만, 에이전트 실험에는 저장소의 합성 사고와 보고서만 사용했다. 운영 DB, 참여자 질문, 유료 API를 사용하지 않는다.

## 1. 벡터 추가 비용

[기존 구현](https://github.com/sokldjs554/five-whys-agent/blob/aedfa7f310888ed3ab79bfe83bb3ca95958ec4c8/src/fivewhys/rag/vectorstore.py)은 32개씩 추가할 때마다 이전 행렬을 다시 복사했다. 32,768행까지 1,024번 추가하면 기존 행 복사만 16,760,832행이다. [수정한 구현](../../../src/fivewhys/rag/vectorstore.py)은 용량이 부족할 때만 두 배로 늘린다. 같은 조건에서 기존 행 복사는 32,736행이다. 사용하지 않는 여유 공간이 생기므로 검색은 실제 저장된 행까지만 수행한다.

| 벡터 수 | 추가 방식 | 색인 시간 중앙값 | 프로세스 최대 RSS 중앙값 | 검색 시간 중앙값 |
|---:|---|---:|---:|---:|
| 4,096 | 기존 | 133.43 ms | 61.5 MiB | 0.36 ms |
| 4,096 | 변경 | 8.30 ms | 55.7 MiB | 0.42 ms |
| 32,768 | 기존 | 4,790.40 ms | 182.4 MiB | 3.19 ms |
| 32,768 | 변경 | 35.77 ms | 135.7 MiB | 3.68 ms |
| 100,000 | 변경만 측정 | 152.33 ms | 378.4 MiB | 18.02 ms |

- Linux x86-64, CPU 할당 4개, OpenBLAS 1스레드. 384차원 float32 단위 벡터를 32행씩 추가했다. 데이터 생성, 임베딩 추론, SQLite와 네트워크는 색인 시간에서 제외했다. RSS에는 입력 배열과 검산 비용도 포함된다.
- 시드 42·43·44마다 새 프로세스로 각각 한 번 실행했다. 기존 방식과 변경 방식에 같은 입력을 주고 시드 43에서는 순서를 바꿨다. 각 실행에서 12개 질의를 전체 정렬 기준과 대조했다. 총 180개 상위 10위 ID 목록이 일치했다. 검색 중앙값은 조건별 36회 기준이다.
- 검색 중앙값은 두 비교 규모 모두 증가했다. 색인 복사 비용을 줄였고 질의 속도 향상은 확인하지 못했다. 실제 V21의 소규모 문서나 전체 조사 시간에 이 개선율을 적용할 수 없다. 10만 행은 추가 검증한 벡터 수이며 실제 문서 수, 이용자 수, 처리 한계와 구분한다.

[측정 코드](../../../scripts/evidence/vector_growth.py) · [측정값과 상위 ID](vectors.json)

## 2. Qwen, LangGraph, MCP, 임베딩 HTTP 서버

llama.cpp b7757의 Qwen2.5-0.5B-Instruct와 ONNX Runtime의 다국어 MiniLM을 별도 로컬 프로세스로 실행했다. LangGraph가 매 요청마다 stdio로 MCP 서버를 열고, 서버는 9개 보고서의 54개 청크와 검색어를 HTTP로 임베딩한다. 공개 V21은 내부 MCP 전송과 해시 벡터를 쓴다.

| 순서 | 실험 | 관측 결과 | Qwen 호출 |
|---|---|---|---:|
| 1 | 연결 풀 오류와 관련된 배포 조사 | 배포 2번, 로그 1690번, 과거 보고서 인용 | 1 |
| 2 | 커넥션 풀과 캐시 스탬피드 비교 | 보고서별 근본 원인 2개 인용 | 1 |
| 3 | 날씨 질문 | 범위 밖으로 보류 | 0 |
| 4 | 실험용 임베딩 프로세스 종료 후 1번 재요청 | 연결 거부, 도구 오류로 보류, 인용 없음 | 0 |
| 5 | 동일 포트에 임베딩 서버 재시작 후 1번 재요청 | 1번과 답변 및 인용 ID 3개 일치 | 1 |

중단 전 임베딩 HTTP 200 응답 7회, 재시작 후 3회를 서버 로그에서 확인했다. 각 시나리오는 1회 실행했다. 재시작과 재요청은 실험 스크립트가 수행했다. 운영 장애 자동 복구나 장기 가용성 수치를 의미하지 않는다.

[실행 스크립트](../../../scripts/evidence/served_recovery.py) · [판정, 호출 순서, 인용과 답변](served.json)

## 3. 실패를 먼저 재현한 경계 조건

수정 전 추가한 10개 검사 중 9개가 실패했다. 잘못된 응답이 검색이나 인용에 들어가는 경로를 확인하고 수정했다. 이후 행렬 재할당 횟수 검사 1개를 추가했다.

- [MCP 검증](../../../tests/test_mcp_tools.py). Python 기본 JSON 디코더가 중복 키 중 마지막 값을 채택했다. 기간 필터가 원본을 다시 직렬화하기 전에 중복 키를 거절하도록 공통 디코더를 적용했다.
- [벡터와 임베딩 검증](../../../tests/test_index_contracts.py). 다른 모델의 같은 차원 응답, 모델 누락, 문자열·불리언 좌표를 거절한다. 비정상 벡터를 추가할 때 기존 색인이 변하지 않는지, 음수 k에서 결과가 노출되지 않는지 검사한다. 서버가 모델명을 거짓으로 반환하는 경우까지 판별할 수는 없다.

## 재현

기준 커밋을 포함한 일반 Git 복제본과 Linux x86-64 환경에서 저장소 루트로 이동한다. [전체 테스트 준비](../integration.md#재현) 후 실행한다. 기준 소스는 Git에서 읽어 SHA-256을 확인한다.

```bash
python -m pip install -e '.[dev,desk-cache,desk-encoder]'
bash scripts/evidence/check.sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
python scripts/evidence/vector_growth.py > /tmp/vectors.json
# 최초 빌드 때 공개 모델과 llama.cpp 다운로드
QWEN_SIZE=0.5 bash deploy/v21/build.sh
export QWEN_HOME="$PWD/runtime"
python scripts/evidence/served_recovery.py > /tmp/served.json
bash deploy/v21/check.sh
```

MiniLM은 [검증된 리비전과 체크섬](../../../scripts/serve_desk_embeddings.sh)을 사용한다. 이번 실행은 기존 로컬 모델을 재사용했다. Qwen 가중치의 SHA-256은 `5a3e55e478d84d87206309d9ef1da860a383495b9eccc627b991b63d6fe916fa`였다. 서버 중단 시 의도한 연결 거부가 표준 오류에 표시된다. 판정과 원자료는 표준 출력 JSON에서 확인한다.
