# 오류 코드 없는 한국어 게이트웨이 조사

“게이트웨이에서 주문 요청이 시간 초과됐습니다”라는 질문에서 Qwen v3는 로그와 문서에 모두 search-service를 질의하고 판단을 보류했다. v4는 로그 도구에 `service=api-gateway`, `query=upstream timeout`을 전달한다. 실제 반환된 게이트웨이 로그 1913에서 주문 요청이 10초를 초과해 504를 돌려준 사실을 확인했다. 모델이 별도로 선택한 문서 질의 `HikariPool connection pool`로 DB 연결 풀 고갈 보고서를 찾아 v2.4.0 배포 기록과 대조했다. [수정 전 공개 기록](https://sokldjs554.github.io/five-whys-agent/desk/?run=qwen-after-fresh-03) · [수정 후 공개 기록](https://sokldjs554.github.io/five-whys-agent/desk/?run=qwen-after-ko-gw-00)

## 어떻게 판정했나

- 질문에서 주문 대상, 게이트웨이 역할, 응답 대기가 만료되는 표현을 조합해 식별한다. 이 경우 로그 질의는 게이트웨이로 한정하고, 보고서 후보는 질문에 대응하는 서비스 식별자와 증상으로 좁힌다. 보고서 ID는 검색 결과에서, 504는 로그 원문에서 확인한다. 답변 검증 단계에서도 다른 서비스의 로그로 게이트웨이 관측을 대신할 수 없도록 했다. [구현과 단위 테스트](https://github.com/sokldjs554/five-whys-agent/commit/04293d9)
- 채점은 답변의 배포 버전·504, 게이트웨이가 남긴 주문 upstream timeout 로그 ID, 기대한 DB 풀 고갈 문서 ID를 확인한다. 인용된 발췌문을 MCP 반환값과 대조한다. 보류는 예상 사유가 일치하고 인용이 비어 있어야 통과한다. 이전 버전이 MySQL이나 주문 서비스 로그로 답한 두 표현도 실패로 셌다.
- 기존 실패 질문 1개, 신규 표현 6개, 보류 조건 5개를 채점기와 함께 수정 전에 고정했다. 첫 구현을 고정한 뒤 한국어 표현 네 개를 추가했다. 첫 별도 평가에서 발견한 출처 오인 한 건은 검증기 보완에 사용했다. 최종 재실행은 동일 문항 회귀 평가다. 보류 조건 중 네 개는 정상 질문의 데이터를 바꾸는 장애 주입이다. 별개의 사용자 문장으로 세지 않았다. [수정 전 고정 조건](https://github.com/sokldjs554/five-whys-agent/blob/4ab3e4b/docs/desk/evaluation/ko-gateway.json) · [구현 고정 후 추가 문항](../ko-gateway-probe.json)
- 보류 조건은 로그 없음, 보고서 없음, 경쟁 배포 기록, 게이트웨이 로그를 동일 장애의 실제 MySQL 로그로 교체한 경우, 증명할 수 없는 매출 피해액이다. 각각의 최종 상태·사유·도구 반환값을 보존했다. [다른 서비스 로그만 있을 때](https://sokldjs554.github.io/five-whys-agent/desk/?run=qwen-after-ko-gw-10)

## 수정 전후 결과

각 문항을 세 번 실행했다. 신규 표현에서 올바른 로그와 보고서를 모두 인용했을 때만 성공으로 셌다.

| 조건 | v3 통과 / 실행 | v4 통과 / 실행 |
|---|---:|---:|
| 기존 실패 문장 | 0/3 | 3/3 |
| 수정 전 고정한 새 표현 6개 | 0/18 | 18/18 |
| 보류 조건 5개 | 15/15 | 15/15 |
| 구현 고정 후 새 표현 4개 | 0/12 | 9/12 |

추가 문항 probe-4의 “주문 중계기가 뒷단의 회신을 못 받아 손을 놓았답니다. 어떤 변경이 연관됐는지 근거를 찾아주세요.”은 여전히 실패했다. 최종 응답은 insufficient_evidence로 보류됐고 인용은 비어 있었다. 초기 v4에서는 주문 서비스 로그로 잘못 답했다. 증상을 정규화할 수 없어도 지목된 중계 지점의 로그가 필요하도록 검증을 보완한 뒤, 최종 v4는 인용 없이 보류했다. 답할 수 있는 문항이므로 여전히 실패로 셌다. [보완 전 원자료](intermediate/)

기존 challenge 21/21회, search-transfer 24/24회, 보고서 비교 30/30회를 통과했다. Redis를 포함한 pytest 136개도 통과했다. [비교 회귀 원본](comparison/)

## 재현 조건

같은 CPU 서버에서 Qwen2.5-1.5B-Instruct Q4_K_M, llama.cpp b7757, 스레드 3개, 슬롯 1개, 컨텍스트 2,048, 모델 시드 42와 온도 0, 같은 합성 주문 장애와 9개 보고서, 해싱 검색, 45초 제한을 사용했다. 각 조건을 3회씩 실행했다. 질문 순서와 채점기는 동일하며 Qwen이 처리하는 요청은 매번 실제 모델을 호출하고 새 MCP 세션을 연다. 이 결과는 같은 사건과 문서에서 표현을 바꾼 실험이다. 구현·측정·판독은 Codex가 수행했다. [모델 준비](../../local-model.md) · [수정 전 원자료](before/) · [수정 후 원자료](after/)

현재 버전의 평가 명령은 다음과 같다. 수정 전에는 구현·근거 검증 모두 이전 소스를 사용한다. 과거 구현을 그대로 재현하려면 `4ab3e4b` 체크아웃에 현재 평가 스크립트와 추가 문항 파일을 복사하고 `FIVEWHYS_PLANNER_VERSION=v3`을 지정한다.

```bash
for split in ko-gateway ko-gateway-probe; do
  FIVEWHYS_PLANNER_VERSION=v4 python scripts/desk_eval.py --mode local \
    --split "$split" --repeats 3 --results-dir /tmp/korean-gateway-v4
done
```
