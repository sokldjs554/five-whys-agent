# 하이브리드 검색에서 매번 읽던 본문 수 줄이기

기존 검색기는 BM25·벡터 순위를 합치기 전에 범위 안의 모든 SQLite 문서 조각을 Python 사전으로 읽었다. 일반 검색은 저장소 전체의 본문을 읽었지만 사용자에게 돌려주는 상위 결과는 5개였다. 변경 후에는 필터가 있을 때만 허용된 ID를 읽고, 순위를 합친 뒤 결과 ID로 본문을 조회한다. BM25 후보 질의와 벡터 점수 계산은 그대로 실행한다. [기준 코드](https://github.com/sokldjs554/five-whys-agent/tree/baaa35b/src/fivewhys/rag) · [변경과 회귀 테스트](https://github.com/sokldjs554/five-whys-agent/commit/d5afda1)

| 자료와 검색 범위 | 변경 전 중앙값 | 변경 후 중앙값 |
|---|---:|---:|
| 원본 54조각 · 전체 | 0.300ms | 0.203ms |
| 원본 54조각 · 섹션 | 0.180ms | 0.171ms |
| 원본 54조각 · 보고서 한 건 | 0.159ms | 0.163ms |
| 합성 27,648조각 · 전체 | 63.818ms | 8.838ms |
| 합성 27,648조각 · 섹션 | 20.935ms | 13.088ms |
| 합성 27,648조각 · 보고서 한 건 | 10.034ms | 10.310ms |

Linux x86-64, 동일 CPU 호스트, 인메모리 SQLite FTS5, 512차원 기본 해싱 임베더, BLAS 스레드 1개를 사용했다. 보고서 9개의 원본 54조각을 그대로 쓴 조건과 조각 본문·벡터를 512번 복제하되 문서 ID를 구분한 조건이다. 조건마다 검색어 3개를 하나씩 예열하고 각 10회씩 실행했다. 표는 같은 범위의 30회 중앙값이다. 18개 조합 모두 상위 결과의 순서·문서 ID·본문·점수를 포함한 SHA-256이 수정 전후 일치했다. 단일 문서 필터에서는 개선을 관측하지 못했다. 인덱싱·모델 추론·HTTP 지연은 타이머 밖이다. 이 자료로 실제 문서 수만 건의 의미 검색 정확도나 고객사 처리량을 추정할 수 없다. [수정 전 원자료](before.json) · [수정 후 원자료](after.json)

수정 후 로컬 REST 경로에서는 한국어 게이트웨이 시간 초과 질문을 Qwen으로 접수했다. 작업 ID로 상태·결과를 읽고 게이트웨이 로그, 배포와 과거 보고서 인용을 확인한 뒤 후속 원문 조회까지 수행했다. 같은 사건의 매출 손실액을 물은 경우 자료 범위를 벗어나 인용 없이 보류했다. [답변·도구 입력과 출력](answered.json) · [보류 기록](withheld.json)

## 재현

프로젝트 루트에서 가상환경을 활성화한 뒤 실행한다. 기준 버전을 별도 체크아웃하고 같은 측정 스크립트의 모듈 검색 경로만 전환한다.

```bash
git worktree add --detach /tmp/fivewhys-search-before baaa35b
OPENBLAS_NUM_THREADS=1 PYTHONPATH=/tmp/fivewhys-search-before/src python scripts/measure_retrieval_scale.py /tmp/before.json
OPENBLAS_NUM_THREADS=1 PYTHONPATH="$PWD/src" python scripts/measure_retrieval_scale.py /tmp/after.json
python -m pytest -q tests/test_rag.py
```
