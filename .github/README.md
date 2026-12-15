# Five Whys AI · 근거를 확인할 수 있는 주문 장애 조사

[**공개 V19 열기**](https://five-whys-ai.ykh13571.chatgpt.site/) · [3분 시연과 재현](https://github.com/sokldjs554/five-whys-agent/blob/7f9a98f84941eb1cf588a869cd911f258c451bec/scale/REPRODUCE.md) · [아키텍처](https://github.com/sokldjs554/five-whys-agent/blob/7f9a98f84941eb1cf588a869cd911f258c451bec/scale/ARCHITECTURE.md) · [실험 결과와 원자료](https://github.com/sokldjs554/five-whys-agent/tree/7f9a98f84941eb1cf588a869cd911f258c451bec/scale) · [제논 공고 대조](https://github.com/sokldjs554/five-whys-agent/blob/7f9a98f84941eb1cf588a869cd911f258c451bec/scale/ROLE.md)

**시작 질문**　주문 연동부가 상류 서버의 응답을 기다리다 끊긴 건 어느 배포와 관련 있어? (개발자 테스트)

Qwen2.5가 조사 계획을 세우고 Python 워커가 MCP로 예제 로그·배포·과거 보고서를 검색한다. 인용을 열어 원문을 보거나 근거가 부족한 경우 보류 사유를 확인할 수 있다. 공개 무료 서버는 유휴 후 첫 응답에 1분 이상 걸릴 수 있다.

## 검증 결과

| 구분 | 실제로 확인한 내용 |
|---|---|
| [기존 외부 평가](https://github.com/sokldjs554/five-whys-agent/blob/7f9a98f84941eb1cf588a869cd911f258c451bec/experiments/five-whys/validation/PAIRED.md) | V10 평가와 V16 로직 재평가 10쌍에서 3.1 → 4.3점. 5쌍 상승, 5쌍 유지. V19의 신규 평가는 아직 진행하지 않았다. |
| [검색 자동 평가](https://github.com/sokldjs554/five-whys-agent/blob/7f9a98f84941eb1cf588a869cd911f258c451bec/experiments/five-whys/submission/SEARCH.md) | 이전 60문항 × 3회 비교에서 V16 → V18 Recall@5 75.8% → 100%. 소규모 주문 예제 자료에 한정한다. |
| [웹 V19와 관측](https://github.com/sokldjs554/five-whys-agent/blob/7f9a98f84941eb1cf588a869cd911f258c451bec/scale/FIELD.md) | [일반 참여](https://five-whys-ai.ykh13571.chatgpt.site/participate)와 [동시 실험](https://five-whys-ai.ykh13571.chatgpt.site/participate?group=1)을 분리했다. 개발자 점검 1건 96.55초. 30분간 분당 1회 HTTP 및 DB 응답 31/31. |
| [Kind에서 실제 Qwen 조사](https://github.com/sokldjs554/five-whys-agent/blob/7f9a98f84941eb1cf588a869cd911f258c451bec/scale/KIND.md) | [수동 실행 성공](https://github.com/sokldjs554/five-whys-agent/actions/runs/49464897140). 워커 삭제 후 작업 16.07초, 모델 서버 중단 후 작업 15.96초에 복구. 각각 2회 시도, 결과 저장 1회. HPA 1 → 3 → 1. |
| [격리 부하 시험](https://github.com/sokldjs554/five-whys-agent/blob/7f9a98f84941eb1cf588a869cd911f258c451bec/scale/METHOD.md) | 1 RPS로 1시간 동안 실제 Qwen 3,601건 완료, p95 488ms. 1.5 RPS 약 75초 × 3회에서 V18 141/339건, 모델을 분리한 Streams 구성 339/339건 완료. 큐와 요청 상한도 달랐다. |
| [과부하와 실패](https://github.com/sokldjs554/five-whys-agent/blob/7f9a98f84941eb1cf588a869cd911f258c451bec/scale/results/lab/summary.csv) | 1,000건 동시 시도 × 3회에서 2워커·모델 2대의 실제 추론 74건 완료, 2,926건 거절. 무모델·캐시·판단 보류 결과는 모델 처리량에서 제외했다. |

![격리된 Qwen 처리량과 지연](https://raw.githubusercontent.com/sokldjs554/five-whys-agent/7f9a98f84941eb1cf588a869cd911f258c451bec/scale/results/bursts.svg)

## 버전과 범위

- [검증 소스](https://github.com/sokldjs554/five-whys-agent/tree/7f9a98f84941eb1cf588a869cd911f258c451bec/scale) `7f9a98f849`. [운영 소스 대조](https://github.com/sokldjs554/five-whys-agent/blob/7f9a98f84941eb1cf588a869cd911f258c451bec/scale/results/live.json)에는 Sites V19, Render 무료 워커 `77d2a25c`, 공개 스크립트 해시가 있다. Redis와 Kubernetes는 별도 격리 환경에서만 사용했다.
- [클러스터 워크플로](https://github.com/sokldjs554/five-whys-agent/actions/workflows/genos-kind.yml)와 [브라우저 검사](https://github.com/sokldjs554/five-whys-agent/actions/workflows/genos-web.yml)는 main에서 수동 실행한다. [모바일과 PC 검사 결과](https://github.com/sokldjs554/five-whys-agent/actions/runs/49464099282).
- [이전 GitHub Pages](https://sokldjs554.github.io/five-whys-agent/desk/)는 기록 재생용이다. GitHub Issues 파일럿은 이전 참여 방식이다. 현재 조사는 첫 줄의 공개 서비스에서 실행한다.
- 이 안내서는 GitHub가 우선 표시하는 `.github/README.md`다. 루트 README는 고정한 모델 서버 빌드의 파일 무결성 검사에 포함돼 당시 원본을 유지한다. [이전 검증 기록](https://github.com/sokldjs554/five-whys-agent/blob/704a4daa83a60a35450f726203aab7fd665bddca/README.md)도 보존했다.
