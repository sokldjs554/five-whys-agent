# Qwen 일반 조사 검색어 개선

게이트웨이 504를 조사하면서 디스크 부족 문서를 찾던 질문과 주문 요청 정체를 조사하면서 다른 서비스 로그를 찾던 질문을 실제 Qwen으로 다시 실행했다. 수정 전 두 질문은 6회 모두 보류했고 수정 후 6회 모두 현재 배포·로그·과거 보고서를 인용했다. [504 수정 전](https://sokldjs554.github.io/five-whys-agent/desk/?run=qwen-before-challenge-02) · [504 수정 후](https://sokldjs554.github.io/five-whys-agent/desk/?run=qwen-after-challenge-02) · [주문 요청 정체](https://sokldjs554.github.io/five-whys-agent/desk/?run=qwen-after-challenge-04)

| 질문 | 수정 전 로그 / 문서 검색어 | 수정 후 로그 / 문서 검색어 | 수정 후 근거 |
|---|---|---|---|
| gateway 504 (challenge-02) | slow query / No space left on device | 504 / slow query | 주문 호출을 기다리던 게이트웨이 로그 1913, v2.4.0 변경 기록, DB 풀 고갈 보고서를 대조했다. |
| order-service 요청 정체 (challenge-04) | search-service / search-service | slow query / HikariPool connection pool | MySQL의 customer_ref 슬로우 쿼리 로그 1690, 동일 컬럼이 등장하는 변경 기록과 과거 장애 문서를 인용했다. |

v2는 과거 보고서 제목·요약에서 뽑은 어휘로만 검색어 후보를 만들었다. 이 과정에서 `order-service`가 분리돼 다른 서비스와 공유하는 접미사가 매칭됐다. v3는 입력에 문서 본문의 서비스명·식별자·오류 코드가 있으면 해당 식별자를 보존하고, 본문에 등장하는 범위와 희소성으로 후보를 좁힌다. Qwen이 도구 순서와 검색어를 고른다. 명시된 HTTP 오류 코드는 로그 질의에 제한 조건으로 적용하고 문서 질의는 별도로 선택한다. 기존 증거 검사기와 MCP 도구는 양쪽 실행에서 동일하다. [구현과 회귀 테스트](https://github.com/sokldjs554/five-whys-agent/commit/0c757da)

## 평가 결과

| 평가 세트 | 근거 답변 v2 → v3 | 올바른 보류 | 관련 문서 회수 v2 → v3 | 전체 v2 → v3 | 모델 호출 v2 / v3 |
|---|---:|---:|---:|---:|---:|
| 기존 challenge 7문항 × 3회 | 9/15 → 15/15 | 6/6 → 6/6 | 15/18 → 18/18 | 15/21 → 21/21 | 18 / 18 |
| 새 질문 8문항 × 3회 | 6/18 → 15/18 | 6/6 → 6/6 | 12/18 → 18/18 | 12/24 → 21/24 | 21 / 21 |

새 질문과 기대 결과는 플래너를 수정하기 전에 커밋했다. 한국어·영어 답변 가능 질문 6개와 배포 기록 충돌·자료에 없는 피해 고객 수 질문 2개다. 모델·도구 입력, 실제 반환값, 인용, 채점 결과와 패키지 버전은 각 폴더의 JSONL과 요약 JSON에 있다. 같은 합성 장애와 문서 9건을 사용했으며, 새 문항은 같은 작성자가 사전 고정했다. 반복 횟수는 서로 다른 사건의 수로 환산할 수 없다. [동결된 질문과 정답](https://github.com/sokldjs554/five-whys-agent/blob/348ed11/docs/desk/evaluation/search-transfer.json) · [수정 전 실행](before/) · [수정 후 실행](after/)

v3에서 남은 실패는 “게이트웨이에서 주문 요청이 시간 초과됐습니다”라는 한국어 질문이다. 세 번 모두 로그 검색어로 search-service를 골라 근거 있는 답변에 실패했다. 관련 문서가 검색 결과에 포함돼도 현재 사건에 맞는 로그가 필요하다. v3 평가를 마친 뒤 별도의 v4 실험에서 이 사례를 개선했다. [v4 수정 전후 및 추가 한국어 표현](../ko-gateway-results/) [보류된 실행](https://sokldjs554.github.io/five-whys-agent/desk/?run=qwen-after-fresh-03)

## 회귀 확인

개발 질문 18/18, 기존 heldout 27/30, 두 보고서 비교 30/30, Redis 포함 회귀 테스트 134개를 통과했다. 기존 heldout의 hold-01은 세 번 모두 실패했다. [개발·heldout 실행](after/) · [비교 회귀 실행](comparison/)

## 재현

같은 Linux CPU 호스트에서 Qwen2.5-1.5B-Instruct Q4_K_M, llama.cpp b7757, CPU 스레드 3개, 슬롯 1개, 컨텍스트 2,048, 온도 0, 시드 42, 기본 해싱 검색기, MCP 사건 시드 42를 사용했다. 질문마다 새 MCP 세션을 열고 45초 제한을 적용했다. Codex가 구현하고 실행했다. [모델 준비](../../local-model.md)

```bash
# 별도 터미널에서 모델을 준비한 뒤 프로젝트 가상환경에서 실행
bash scripts/serve_desk_model.sh
```

```bash
for version in v2 v3; do
  for split in challenge search-transfer; do
    FIVEWHYS_PLANNER_VERSION="$version" python scripts/desk_eval.py --mode local \
      --split "$split" --repeats 3 --results-dir "/tmp/query-quality-$version"
  done
done
```
