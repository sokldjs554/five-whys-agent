# 오류 코드가 없는 주문 중계기 신고

“주문 중계기가 뒷단의 회신을 못 받아 손을 놓았답니다”는 기존 Qwen 플래너가 세 차례 모두 보류한 질문이다. 답변하려면 현재 주문 배포, 장애 시간대의 게이트웨이 로그, 관련 과거 보고서를 함께 찾아야 한다. 질문에는 504라는 숫자가 없다. [같은 질문의 수정 전 재생](https://sokldjs554.github.io/five-whys-agent/desk/?run=qwen-before-reply-0) · [수정 후 재생](https://sokldjs554.github.io/five-whys-agent/desk/?run=qwen-after-reply-0)

| 평가 단위 | 수정 전 | 수정 후 |
|---|---:|---:|
| 알려진 실패 문장 1개 × 3회, 근거 일치 | 0/3 | 3/3 |
| 수정 전에 고정한 새 표현 3개 × 3회, 근거 일치 | 0/9 | 9/9 |
| 구현 커밋 후 작성한 추가 표현 3개 × 3회, 근거 일치 | 0/9 | 9/9 |
| 로그 없음·보고서 없음·배포 충돌·다른 서비스 로그·매출 질문 5조건 × 3회, 기대 사유로 보류 | 15/15 | 15/15 |

구현 전 [문항 고정 커밋](https://github.com/sokldjs554/five-whys-agent/commit/108b9d9)에서 실패 문장, 첫 세 표현과 보류 조건을 확정했다. 이후 [플래너 v5 구현](https://github.com/sokldjs554/five-whys-agent/commit/1207bd7)을 커밋하고 [추가 3문항](../ko-reply-probe.json)을 작성했다. 첫 세트는 이전 소스와 새 소스를 대조했다. 추가 세트는 같은 코드에서 플래너 버전을 v4와 v5로 바꿔 대조했다. 조건별로 같은 문항, 합성 장애, 모델·시드·온도·슬롯 수를 사용했다. 보류 조건 중 매출 질문은 범위 검사에서 끝나므로 최초 27번의 조사 중 모델 요청은 버전별로 24번이다. 반복 실행은 같은 문항에 대한 재현성 검사다. 모두 Codex가 작성·실행한 평가이며 실제 이용자의 독립 표본은 없다. [수정 전 원본](before/) · [수정 후 원본](after/)

## 검색과 검증에서 달라진 부분

첫 수정은 로그 출처를 `api-gateway`로 제한하고 뒷단 서비스 이름인 `order-service`를 검색했다. 상위 5개가 회로 차단기 경고로 채워져 첫 세트의 답변 가능 문항은 0/12였다. 최종 수정은 주문, 게이트웨이 역할, 회신 미수신을 함께 표현한 질문에서 뒷단 통신을 뜻하는 `upstream`을 로그 검색어로 사용한다. 보고서 검색어는 Qwen이 별도로 선택한다. [중간 실패 원본](component-only/) · [계획 코드](../../../../src/fivewhys/desk/local_model.py)

수정 후 해당 문장의 인용을 열면 게이트웨이 로그 `log:1913`에 order-service 대기 10초 초과와 HTTP 504가 나온다. `change:2`는 v2.4.0 배포의 customer_ref 조건 추가를 보여 준다. 검증기는 이 기록과 연결 풀 고갈 보고서의 원문을 확인한 뒤 쿼리 변경을 원인 후보로 제시한다. 기존 한국어 게이트웨이 문항 12개 × 3회는 36/36, 기존 추가 표현 4개 × 3회는 12/12를 통과했다. 기존 추가 표현에는 위의 알려진 실패 문장이 포함돼 있다. [근거 판정 코드](../../../../src/fivewhys/desk/evidence.py) · [기존 12문항 회귀](after/local-ko-gateway-summary.json) · [기존 추가 표현 회귀](after/local-ko-gateway-probe-summary.json)

## 재현

Linux x86-64 CPU에서 Qwen2.5-1.5B-Instruct Q4_K_M, llama.cpp b7757, 스레드 3개·슬롯 1개·컨텍스트 2,048, 온도 0·시드 42로 실행했다. 모델은 검색 계획에 쓰이며 최종 문장은 검증된 인용으로 구성한다. 시스템 부하를 통제한 지연 비교는 이번 평가에 포함하지 않았다. 복수 장애가 섞인 실제 신고나 임의의 한국어 표현에 대한 정확도는 추가 자료가 있어야 판단할 수 있다. [모델 설치와 실행](../../local-model.md)

```bash
for version in v4 v5; do
  for suite in ko-missing-reply ko-reply-probe; do
    FIVEWHYS_PLANNER_VERSION="$version" python scripts/desk_eval.py \
      --mode local --split "$suite" --repeats 3 --results-dir "/tmp/desk-reply-$version"
  done
done
```
