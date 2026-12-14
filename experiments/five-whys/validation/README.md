# Five Whys AI 검증 기록

[실제 공개 데모](https://five-whys-ai.ykh13571.chatgpt.site/) · [운영 평가 10쌍](PAIRED.md) · [검색 자동 평가](SEARCH.md) · [부하와 장애 복구](LOAD.md) · [제논 공고 대조와 수행 주체](ROLE.md) · [재현 방법](REPRODUCE.md)

운영 평가의 단위는 **연결이 확인된 질문 쌍**이다. 검색 평가는 **버전별 60문항 × 3회**다. 부하 시험은 **Locust의 합성 요청**이다. 모두 분모가 다르다. 실제 참여자의 의견과 개인 링크를 공개하지 않는다. 자동 평가 결과를 실제 만족도로 환산하지 않는다.

## 시스템 구조

```mermaid
flowchart TB
  subgraph Live["공개 V17 · V16 답변 로직"]
    U["Next.js 정적 화면"] -->|"질문 · 결과 조회"| W["Worker API · 범위와 시간 확인"]
    V["참여자 전용 링크"] -->|"코드 확인 · 재평가"| W
    A["소유자 대시보드"] -->|"연결 승인 · 이력 비교"| W
    W -->|"작업 · 권한 · 점수 수정 이력"| DB[("D1")]
    W -->|"범위 밖 사유와 다음 확인 사항"| U
    DB <-->|"API를 통한 작업 획득·완료"| P["Python 조사 워커"]
    P --> Q["llama.cpp · Qwen 0.5B"]
    Q -->|"제한된 조사 계획"| M["인자 검증 · MCP 메모리 세션"]
    M --> L["주문 예제 로그와 변경 이력"]
    M --> R["보고서 · BM25와 해시 벡터"]
    L --> E["근거 대조"]
    R --> E
    E -->|"처리 토큰과 결과"| W
  end
  subgraph Offline["격리 검증 · 별도 SQLite"]
    T["신규 50문항과 비공개 10문항"] --> S["검색어 정규화 · RRF · 재정렬 · 범위 검증"]
    S --> B["MiniLM ONNX · 384차원"]
    S --> C["필수 근거 회수 · 보류 · 인용 검사"]
    X["Locust"] --> J["작업 큐와 독립 소비자"]
    J --> F["공유 Qwen 서버 · 1/2/4 슬롯"]
    J --> D["Redis 알림 시험과 장애 주입"]
    G["별도 LangGraph"] --> H["Qwen 계획 · stdio MCP"]
  end
```

## 버전 대조

- 공개 URL의 Sites V17 배포 성공 상태와 소스 커밋 `02afda82f56ad0b4baca5d1035a5b41fadd2854d`를 확인했다. 기준선 V16은 `d6bc268a4ada698010d67f06b64853a441671c77`이다. V17의 /api/session에서 보이는 V16은 답변 생성 릴리스다.
- GitHub의 [site](../site/)에 재평가 UI·라우팅, [base](../base/)에 조사 로직과 공통 파일이 있다. 공개 저장소와 Sites는 별도 Git 이력이다. 기존 GitHub 스냅샷의 Next 설정에 공백과 줄바꿈 차이가 있어 원본 형식으로 맞췄다. 선별한 38개 파일을 Sites 커밋과 바이트 단위로 대조했다. [파일별 해시](results/deployment.json)
- 전체 호스팅 번들과 GitHub 저장소의 동일성을 주장하지 않는다. 소유자용 저장 자료, 환경 설정, 비밀값 및 운영 DB는 제외했다. 별도 Python 서버의 현재 컨테이너 해시는 검증하지 않았다. 이 디렉터리의 실험용 검색 경로와 부하·복구 코드는 공개 서비스에 배포하지 않았다.

## 검증 파일

- [새 원본 ZIP](raw/)과 [이전 원본 ZIP](../results/raw/)을 함께 사용한다. 검색 원본에는 합성 질문만 포함한다. 운영 질문을 반복 실행한 결과는 집계만 공개한다.
- [공개 조사 코드](../site/worker/main.js), [원문 인용 검증](../base/worker/quality.mjs), [서버 계획기](../base/runner/backend/phase.py), [격리 검색 개선](search/refine.py), [검증 기준](search/plan.json)
- [재평가 계산](search/summarize.py), [운영 집계](results/paired.json), [회귀 검사 결과](results/regressions.md)
