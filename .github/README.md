# Five Whys AI · 주문 장애 조사

[**공개 V18 열기**](https://five-whys-ai.ykh13571.chatgpt.site/) · [3분 시연 순서](https://github.com/sokldjs554/five-whys-agent/blob/89b0595f9528a47d417732355a275a8a347b9782/experiments/five-whys/submission/DEMO.md) · [구조와 배포 확인](https://github.com/sokldjs554/five-whys-agent/blob/89b0595f9528a47d417732355a275a8a347b9782/experiments/five-whys/submission/README.md) · [재현과 디버깅](https://github.com/sokldjs554/five-whys-agent/blob/89b0595f9528a47d417732355a275a8a347b9782/experiments/five-whys/submission/PRACTICE.md) · [제논 공고 대조](https://github.com/sokldjs554/five-whys-agent/blob/89b0595f9528a47d417732355a275a8a347b9782/experiments/five-whys/submission/ROLE.md)

**시작 질문**　주문 연동부가 상류 서버의 응답을 기다리다 끊긴 건 어느 배포와 관련 있어? (개발자 테스트)

Qwen이 도구 실행 계획을 세운다. Python 워커가 MCP로 주문 예제 로그, 배포 이력, 과거 보고서를 조회한다. 결과에서 인용 번호를 누르면 원문이 열린다. 지원 범위 밖인 매출 손실액을 물으면 추가로 필요한 자료를 안내한다. 공개 시연 시에는 위의 개발자 테스트 표시를 유지하고 개인·기업 정보를 넣지 않는다.

[공개 배포 확인](https://github.com/sokldjs554/five-whys-agent/blob/89b0595f9528a47d417732355a275a8a347b9782/experiments/five-whys/submission/results/live.json)에서 첫 조사 한 건은 큐 대기 31.08초를 포함해 54.83초가 걸렸다. 무료 서비스에서 응답이 늦으면 같은 질문을 여러 번 제출하지 않고 조사 기록에서 진행 상황을 확인할 수 있다.

## 확인한 범위

| 검증 | 결과와 한계 |
|---|---|
| [실제 평가](https://github.com/sokldjs554/five-whys-agent/blob/89b0595f9528a47d417732355a275a8a347b9782/experiments/five-whys/validation/PAIRED.md) | 기존 V10과 V16 재평가 10쌍의 만족도 3.1 → 4.3점. V18에 대한 신규 평가는 아직 없다. |
| [검색과 보류](https://github.com/sokldjs554/five-whys-agent/blob/89b0595f9528a47d417732355a275a8a347b9782/experiments/five-whys/submission/SEARCH.md) | V16과 V18 각 60문항 × 3회. Recall@5 75.8% → 100%, 불필요 보류 15/90 → 0/90. 필수 근거 전부 회수@3은 19.4%로 같았고 p95는 891 → 955ms로 늘었다. |
| [격리 부하](https://github.com/sokldjs554/five-whys-agent/blob/89b0595f9528a47d417732355a275a8a347b9782/experiments/five-whys/submission/LOAD.md) | 격리 0.4 RPS, 1,800.39초간 721/721건 완료, p95 523ms. 동시 20·50·100건 급증 시 제한적 재시도로 108/510 → 208/510건을 완료했으나 완료 p95도 길어졌다. |
| [Kubernetes](https://github.com/sokldjs554/five-whys-agent/blob/89b0595f9528a47d417732355a275a8a347b9782/experiments/five-whys/submission/kube/README.md) | K3s 노드 등록과 대체 Pod 생성까지만 확인했다. cgroup 권한 문제로 애플리케이션 기동·복구와 HPA는 미검증이다. |

## 코드와 데모 구분

- [최종 검증 소스와 결과](https://github.com/sokldjs554/five-whys-agent/tree/89b0595f9528a47d417732355a275a8a347b9782/experiments/five-whys/submission/)는 별도 검증 브랜치의 커밋 `89b0595f95`에 고정했다. 공개 웹은 Sites V18이며 [운영 코드 해시](https://github.com/sokldjs554/five-whys-agent/blob/89b0595f9528a47d417732355a275a8a347b9782/experiments/five-whys/submission/results/source.sha256)를 대조했다. Render의 Qwen2.5-0.5B-Instruct 서버는 [77d2a25c](https://github.com/sokldjs554/five-whys-agent/commit/77d2a25c4d12b8cb2cd997f44533663b84a5e38a)를 유지한다. 검색 재정렬과 MiniLM은 실험용이다.
- [이전 GitHub Pages](https://sokldjs554.github.io/five-whys-agent/desk/)는 기록 재생용이다. GitHub Issues 파일럿은 이전 참여 방식이다. 현재 조사는 첫 줄의 공개 서비스에서 실행한다.
- 이 안내서는 GitHub가 우선 표시하는 `.github/README.md`다. 루트 README는 고정한 모델 서버 빌드의 파일 무결성 검사에 포함돼 당시 원본을 유지한다. [이전 검증 기록](https://github.com/sokldjs554/five-whys-agent/blob/704a4daa83a60a35450f726203aab7fd665bddca/README.md)도 보존했다.
