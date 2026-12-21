// The index is a frozen scenario. A selector value alone is not evidence of subject or time.
const windowLabel = "2026년 7월 3일 14:00~14:15 KST 주문 장애 예제";
const scope = "조사 범위 확인";
const poolDoc = "2025-11-14-db-connection-pool",
  cacheDoc = "2025-01-17-cache-stampede";
const advice = {
  deploymentOutcome: [
    "배포 이력은 확인했지만 롤백 실행 여부와 효과는 확인할 수 없습니다.",
    "롤백 완료 시각과 전후 버전별 요청량, 지연과 오류율을 비교하세요.",
    "해당 배포를 되돌린 시각과 전후 오류율이 있나요?",
  ],
  recoveryWindow: [
    "이 예제의 로그 조회 범위는 7월 3일 14:00~14:15 KST입니다. 자료의 끝을 복구 시점으로 볼 수 없어 장애 지속 시간을 확정할 수 없습니다.",
    "구간 전후의 성공률, 정상 응답 지연과 복구 선언을 대조하세요.",
    "14:15 이후 정상화 여부를 확인할 수 있는 지표가 있나요?",
  ],
  schema: [
    "느린 실행만으로 인덱스 존재 여부나 사용 여부를 단정할 수 없습니다.",
    "장애 당시 스키마와 인덱스 목록, 동일한 조건의 EXPLAIN을 대조하세요.",
    "당시 테이블 정의와 실행 계획을 볼 수 있나요?",
  ],
  onset: [
    "검색된 한 시점만으로 최초 이상 시각과 서비스 간 발생 순서를 확정할 수 없습니다.",
    "같은 시간대의 게이트웨이, 주문 서버, DB 기록을 시각순으로 정렬해 최초 경고와 오류를 구분하세요.",
    "인용 시각보다 앞선 구간의 경고와 오류 로그가 있나요?",
  ],
  identifier: [
    "요청 ID별 로그가 없어 해당 요청이 이 장애에 포함됐는지는 확인할 수 없습니다.",
    "같은 요청 ID의 추적 로그와 발생 시각을 대조해 주세요.",
    "주문 서비스에서 어떤 증상이 발생했나요?",
  ],
  rec: [
    "추천 입력과 배치 이력이 없어 빈 입력과 오래된 값을 구별할 수 없습니다.",
    "마지막 적재 성공 시각과 실제 읽은 데이터 버전을 비교하세요. 입력 누락률과 기본 추천 전환 기록을 같은 요청 단위로 확인하세요.",
    "마지막 갱신 시각과 기본 추천 전환 여부를 알 수 있나요?",
  ],
  inference: [
    "주문 로그에는 모델 대기열과 첫 출력 시각이 없습니다. HTTP 성공만으로 생성 지연을 판단할 수 없습니다.",
    "접수→모델 호출과 호출→첫 토큰을 분리하세요. 첫 구간은 대기열과 전처리, 둘째는 모델 처리와 전송 지연을 대조하세요.",
    "같은 요청에서 접수·호출 시작·첫 토큰 사이 간격은 각각 몇 초인가요?",
  ],
  vision: [
    "모델과 이미지 전처리의 변경 이력이 없어 어느 변경의 영향인지 분리할 수 없습니다.",
    "동일 이미지로 이전·신규 가중치와 리사이즈 설정을 교차 실행하고 한 번에 한 요인만 바꿔 결과를 비교하세요.",
    "모델 버전과 전처리 설정 중 하나만 바꾸면 결과가 어떻게 달라지나요?",
  ],
  access: [
    "계정별 문서 접근 범위와 검색 결과가 없습니다. 로그인만으로 권한 차이를 판정할 수 없습니다.",
    "계정 이름을 제외하고 동일 질문의 검색 문서 목록을 비교하세요. 권한 필터 적용 전후에 문서가 빠지는지 확인하세요.",
    "두 계정에서 권한 필터 적용 전후 문서 수가 어떻게 달라지나요?",
  ],
  retrieval: [
    "검색된 문서와 모델에 전달한 문맥이 없어 검색 누락과 답변 오류를 구별할 수 없습니다.",
    "실제 검색된 정책 문서와 모델 입력, 최종 답변을 차례로 대조하세요. 올바른 정책이 입력에 포함됐는지부터 확인하세요.",
    "해당 정책이 검색 결과와 모델 입력에 각각 있었나요?",
  ],
  duplicate: [
    "제출과 생성 요청의 연결 기록이 없어 중복 전송과 서버 재처리를 구별할 수 없습니다.",
    "발급된 두 건의 요청 ID가 같은지 대조하세요. 서버 수신 횟수, 재시도 이력과 멱등 키 적용 여부를 확인하세요.",
    "서버에서 받은 요청은 몇 건이며 두 건의 멱등 키가 같았나요?",
  ],
  deploy: [
    "배포와 장애의 시간 간격만으로 인과관계를 확인할 수 없습니다. 대상 서비스와 롤백 기록이 필요합니다.",
    "동일 시간대 배포·롤백 완료 시각과 버전별 오류율을 맞춰 보고 설정 변경 및 의존 서비스 오류도 확인하세요.",
    "어느 서비스이며 배포와 롤백은 각각 언제 완료됐나요?",
  ],
  time: [
    windowLabel +
      "와 질문의 발생 시점이 일치하지 않습니다. 과거 증상만으로 이번 원인을 확정할 수 없습니다.",
    "해당 시간대 요청량과 쿼리 p95, 풀 사용률·연결 대기 시간을 같은 간격으로 비교하세요. 쿼리 지연과 유입 증가 중 어느 변화가 먼저인지 확인하세요.",
    "발생 날짜와 시각, 직전 대비 요청량과 쿼리 지연은 어떻게 변했나요?",
  ],
  sequence: [
    "현재 캐시와 DB의 시계열이 없어 선후관계는 보류합니다.",
    "시계를 맞춘 뒤 캐시 만료·미스율, 동일 키 조회량, DB 연결 대기 시작점을 나란히 비교하세요.",
    "미스율과 풀 대기가 처음 상승한 시각은 각각 언제인가요?",
  ],
  finance: [
    "거래별 결제 결과와 금액이 없어 실제 매출 손실을 계산할 수 없습니다.",
    "장애 중 결제를 시도한 주문을 중복 제거하고 나중에 결제에 성공한 주문을 제외하세요. 잔여 금액도 이탈 여부를 확인하기 전까지 추정치입니다.",
    "결제 시도와 재결제 성공을 중복 제거한 집계가 있나요?",
  ],
  count: [
    "대상별 집계와 전체 모수가 없어 피해 규모나 비율을 산출할 수 없습니다.",
    "동일 시간 구간에서 중복과 재시도를 제외한 실패 건수 및 전체 건수를 확인하세요.",
    "대상과 집계 구간, 중복 제거 기준은 무엇인가요?",
  ],
  conflict: [
    "요청 조건과 상태 코드가 서로 다르거나 보유 로그의 증상과 맞지 않습니다.",
    "동일 요청인지 먼저 대조하고 게이트웨이와 애플리케이션에서 남긴 시각, 상태 코드, 재시도를 구분하세요.",
    "같은 요청에서 어느 계층이 어떤 코드를 반환했나요?",
  ],
  evidence: [
    "선택한 기간의 배포·증상·원문을 함께 검증할 수 없습니다.",
    "조사 기간에 장애 전 배포가 포함되는지 확인하고 로그의 서비스와 시각, 오류 코드 또는 버전을 대조하세요.",
    "발생 시각과 서비스, 관측한 오류는 무엇인가요?",
  ],
  other: [
    "현재 자료는 " +
      windowLabel +
      "와 과거 장애 보고서입니다. 질문 대상에 해당하는 실행 기록이 없습니다.",
    "해당 서비스의 오류 로그, 직전 배포 이력 및 같은 시각의 지연 지표를 확인하세요. 개인정보와 원본 식별자는 제외해 주세요.",
    "어느 서비스에서 언제 어떤 증상이 발생했나요?",
  ],
};
export function hold(key, prior = {}) {
  const [detail, next, followUp] = advice[key];
  return {
    ...prior,
    status: "held",
    reason: prior.reason === "conflict" ? "conflict" : "insufficient_evidence",
    scopeReason: key,
    summary: detail,
    points: [],
    sources: [],
    advice: next,
    followUp,
    model: prior.model || scope,
    modelCalls: prior.modelCalls || 0,
    steps: [
      ...(prior.steps || []).filter((s) => s.tool !== "verify"),
      { tool: "scope", title: scope, detail, ms: null },
    ],
  };
}
const domains = [
  [/추천|피드랭킹|개인화|recommen/, "rec"],
  [/이미지|리사이즈|전처리|분류기|가중치/, "vision"],
  [/계정|권한|접근제어|접근범위/, "access"],
  [/티켓|중복(처리|신청|접수|전송)|두번(처리|보낸)/, "duplicate"],
  [/정책|규정|환불|교환|문서검색|검색문서|rag\b/, "retrieval"],
  [
    /모델|llm|토큰|챗봇|생성ai|첫(글자|출력|문자|단어)|스트리밍|추론|ttft|답변/,
    "inference",
  ],
  [
    /상품|카탈로그|정산|물류|결제|쿠폰|배송|장바구니|인증|로그인|재고|회원|검색서비스|검색엔진|영상|광고|동영상|채팅|알림|상담|payment|billing|shipping|inventory|vector|벡터/,
    "other",
  ],
];
function timeScope(q) {
  const dates = [
    ...q.matchAll(
      /(?:(\d{4})(?:년|[-./]))?(\d{1,2})(?:월|[-./])(\d{1,2})(?:일|(?=\D|$))/g,
    ),
  ];
  const times = [
    ...q.matchAll(/(오전|오후|새벽|밤)?(\d{1,2})(?:시|:)(?:(\d{1,2})분?)?/g),
  ];
  const live =
    /지금|금일|오늘|어제|이번|현재|실시간|방금|조금전|지난주|오늘자|새벽|어젯|그제|오늘밤|발생중|today|yesterday|ongoing/.test(
      q,
    );
  const wrong =
    dates.some(([, y, m, d]) => (y && +y !== 2026) || +m !== 7 || +d !== 3) ||
    times.some(([, a, h, m]) => {
      const hr = +h + (a === "오후" && +h < 12 ? 12 : 0);
      return (hr !== 14 && hr !== 13) || (hr === 14 && +m > 15);
    });
  return { live, wrong, times };
}
export function assess(question, security = null) {
  const q = question
    .normalize("NFKC")
    .toLowerCase()
    .replace(/\((운영 점검 [a-h]|개발자 테스트)\)$/, "")
    .replace(/\s+/g, "");
  if (security && security.scopeReason !== "revenue") return { hold: security };
  const metric =
    security || /매출|손실액|거래액|revenue/.test(q)
      ? "finance"
      : /(피해|고객|사용자|실패|주문)수|몇(명|건)|오류율|장애율|복구시간/.test(
            q,
          )
        ? "count"
        : null;
  const time = timeScope(q.replace(/v\d+(\.\d+)+/g, ""));
  const cache = /캐시|스탬피드|stampede|cachemiss/.test(q);
  const sql = /slowquery|슬로우|느린쿼리|customer_ref|풀스캔/.test(q);
  const pool =
    /커넥션|연결풀|db(풀|연결)|hikari|connectionpool|dbpool|풀(소진|고갈|부족)|풀이고갈/.test(
      q,
    );
  const gateway = /504|게이트웨이|중계|프록시|upstream|gateway|관문|앞단/.test(
    q,
  );
  const order = /주문|오더|orders?/.test(q);
  const historical = /과거|예전|이전|사례|보고서|기록에도|문서|postmortem/.test(
    q,
  );
  const compare =
    /비교|차이|대조|공통|다르|달라|선후|순서|먼저|각각|contrast|versus|compare/.test(
      q,
    );
  const independent = /원인|근거|로그|이유|왜|어떤배포|배포영향/.test(q);
  const reports =
    cache &&
    (pool || sql) &&
    (compare || historical) &&
    (!time.live || historical || /비교|대조/.test(q));
  // A comparison cannot borrow the default order service to stand for another system.
  const named = [
    ...question
      .toLowerCase()
      .matchAll(/([가-힣a-z_-]+)\s*(서비스|시스템|엔진|api|서버|플랫폼)/g),
  ].map((m) => m[1]);
  const foreign = named.some(
    (n) =>
      !/(주문|오더|앞단|게이트웨이|orders?|db|mysql|api|gateway|전체|같은|어느|해당|중계)$/.test(
        n,
      ),
  );
  if (reports && !foreign && !/추천|모델|챗봇/.test(q))
    return {
      kind: "reports",
      query:
        "커넥션 풀 고갈 보고서와 캐시 스탬피드 보고서의 근본 원인을 비교해 줘.",
      pending: [
        ...(time.live || time.wrong || /이번|지금|동시/.test(q)
          ? ["sequence"]
          : []),
        ...(metric ? [metric] : []),
      ],
    };
  if (
    metric === "finance" &&
    !(order && independent && (gateway || sql || pool))
  )
    return { hold: hold("finance") };
  if (/롤백/.test(q) && !order && !historical) return { hold: hold("deploy") };
  // Other named archival pairs are still resolved by the original catalog.
  if (
    !time.live &&
    historical &&
    compare &&
    /인증서|kafka|카프카|dns|디스크|설정|롤백|oom|메모리/.test(q)
  )
    return { kind: "catalog", query: question, pending: [] };
  const cross = domains.find(([re]) =>
    re.test(q.replace(/피해고객수|사용자수/g, "")),
  );
  const services =
    question.toLowerCase().match(/[a-z]+(?:-[a-z]+)*-service\b/g) || [];
  if (
    cross ||
    foreign ||
    services.some((s) => s !== "order-service") ||
    /메모리|디스크|인증서|dns|oom|k8s|쿠버네티스|kafka|cpu|tcp|tls|데드락|교착|네트워크단절|패킷손실/.test(
      q,
    )
  )
    return { hold: hold(cross?.[1] || "other") };
  if (cache) return { hold: hold("sequence") };
  const codes =
    q
      .replace(/v[\d.]+/g, "")
      .match(/(?<![\d.])[2-5]\d\d(?![\d.]|ms|초|건|명)/g) || [];
  if (
    codes.some((c) => c !== "504") ||
    /504.{0,6}(아니|아님|없)|고갈.{0,4}(아니|없)|상충|서로모순/.test(q)
  )
    return { hold: hold("conflict") };
  if (time.live || time.wrong) return { hold: hold("time") };
  const rollback = /롤백/.test(q);
  if (rollback && !(order && /배포|릴리스|패치|로그/.test(q)))
    return { hold: hold("deploy") };
  const recovery = order && /정상화|복구|지속시간|몇분|얼마나오래/.test(q);
  const onset = /최초|처음|가장먼저|제일먼저|어느구간에서시작/.test(q);
  const indexQuestion = sql && /인덱스|색인/.test(q);
  const audience = order && /고객|사용자/.test(q) && /공지|안내|설명|뭐라고/.test(q);
  const prevention = order && /예방|재발방지|다시.{0,8}않|막으려/.test(q);
  if (metric && !(independent && (order || pool || gateway)))
    return { hold: hold(metric) };
  if ((q.match(/v\d+(?:\.\d+)+/g) || []).some((v) => v !== "v2.4.0"))
    return { hold: hold("evidence") };
  if (recovery && !metric && !rollback && !/로그|배포|원인|근거/.test(q))
    return { hold: hold("recoveryWindow") };
  const label = gateway
    ? "게이트웨이"
    : sql
      ? "slow query customer_ref"
      : pool
        ? "HikariPool"
        : "";
  const topic = order || sql || pool || gateway;
  if (!topic && /(?:[가-힣a-z]+)(?:서비스|시스템|서버|api|엔진)/.test(q))
    return { hold: hold("other") };
  const clue =
    /장애|오류|버벅|느려|느린|느리|지연|변경|배포|로그|타임아웃|대기|초과|에러|원인|멈|끊|영향|고갈|소진|바닥|로딩|이유|문제|분석|실패|조사|먹통|timeout|답이안|안떠|안돼|못받|안와|회신|폭증|달라/.test(
      q,
    );
  const query =
    topic && (clue || gateway || sql || pool)
      ? "주문 서비스 " +
        label +
        " 장애 원인 조사 · " +
        (metric ? "배포 이력과 오류 로그" : question)
      : question;
  return {
    kind: "order",
    query,
    audience, prevention,
    pending: [
      ...(rollback ? ["deploymentOutcome"] : []),
      ...(recovery ? ["recoveryWindow"] : []),
      ...(indexQuestion ? ["schema"] : []),
      ...(onset ? ["onset"] : []),
      ...(metric ? [metric] : []),
    ],
    symptom: gateway ? "gateway" : sql ? "sql" : pool ? "pool" : null,
    time,
  };
}

function matchesSource(s, steps) {
  const [type, key] = s.key.split(":");
  const tool = {
    doc: "search_past_incidents",
    change: "list_change_events",
    log: "search_logs",
  }[type];
  return (
    tool &&
    steps.some(
      (t) =>
        t.tool === tool &&
        t.data?.status === "ok" &&
        Array.isArray(t.data.output) &&
        t.data.output.some((r) =>
          type === "doc"
            ? r.doc === key && r.text === s.raw
            : String(r.id) === key &&
              r.service === s.record?.service &&
              r.ts === s.record.ts &&
              r.level === s.record.level &&
              r.kind === s.record.kind &&
              (r.description || r.message) === s.raw,
        ),
    )
  );
}
function symptomOf(log) {
  const r = log.record;
  if (
    !/^(WARN|ERROR|FATAL)$/.test(r.level) ||
    !/^2026-07-03T14:(0\d|1[0-4]):.*\+09:00$/.test(r.ts)
  )
    return;
  if (
    r.service === "api-gateway" &&
    /timeout.*order-service.*504/i.test(log.raw)
  )
    return "gateway";
  if (
    r.service === "mysql" &&
    /slow query.*orders.*customer_ref/i.test(log.raw)
  )
    return "sql";
  if (
    r.service === "order-service" &&
    /HikariPool.*(exceeds|timed out)/i.test(log.raw)
  )
    return "pool";
}
export function reconcile(plan, r) {
  if (r.status === "failed") return r;
  if (plan.hold) return plan.hold;
  const stop = () =>
    hold(
      r.reason === "conflict"
        ? "conflict"
        : r.reason === "out_of_scope"
          ? "other"
          : "evidence",
      r,
    );
  if (
    r.status !== "answered" ||
    r.reason !== "verified" ||
    !r.sources?.length ||
    !r.steps?.length ||
    !r.points?.length
  )
    return stop();
  const records = new Map();
  for (const step of r.steps) {
    if (
      !["search_logs", "list_change_events", "search_past_incidents"].includes(
        step.tool,
      )
    )
      continue;
    if (step.data?.status !== "ok" || !Array.isArray(step.data?.output))
      return stop();
    for (const row of step.data.output) {
      const k =
        step.tool + ":" + (row.doc ? row.doc + "/" + row.section : row.id);
      const value = JSON.stringify([
        row.ts,
        row.service,
        row.message,
        row.description,
        row.text,
      ]);
      if (records.has(k) && records.get(k) !== value)
        return hold("conflict", r);
      records.set(k, value);
    }
  }
  const src = r.sources,
    points = r.points.map((p) => ({ ...p }));
  if (
    !src.every((s) => s.key && s.raw && matchesSource(s, r.steps)) ||
    !points.every((p) =>
      p.refs?.every((n) => Number.isInteger(n) && n >= 1 && n <= src.length),
    )
  )
    return stop();
  let summary,
    adviceText = r.advice,
    followUp;
  if (plan.kind === "order") {
    const change = src.find((s) => s.key.startsWith("change:")),
      log = src.find((s) => s.key.startsWith("log:"));
    if (
      !change ||
      !log ||
      change.record.service !== "order-service" ||
      change.record.kind !== "deploy" ||
      !/^2026-07-03T13:/.test(change.record.ts) ||
      !/v2\.4\.0.*customer_ref/.test(change.raw) ||
      !symptomOf(log) ||
      (plan.symptom && plan.symptom !== symptomOf(log))
    )
      return stop();
    if (
      plan.time.times.some(
        ([, a, h, m]) =>
          m &&
          !(+h === 13 ? [change] : [log]).some(
            (s) => +s.record.ts.slice(14, 16) === +m,
          ),
      )
    )
      return stop();
    if (
      src.some(
        (s) =>
          s !== change &&
          s !== log &&
          !s.key.startsWith("doc:" + poolDoc + ":"),
      )
    )
      return stop();
    const doc = src.find((s) => s.key.startsWith("doc:"));
    if (
      doc &&
      !(
        /(비인덱스|인덱스 없|풀스캔)/.test(doc.raw) &&
        /커넥션|연결|점유/.test(doc.raw)
      )
    )
      return stop();
    const ref = (s) => [src.indexOf(s) + 1];
    summary = "7월 3일 주문 장애 예제에서 확인한 배포와 증상";
    const observed = {
      gateway: "게이트웨이가 주문 응답을 기다리다 504를 반환했습니다.",
      pool: /timed out/i.test(log.raw)
        ? "HikariPool이 DB 커넥션을 얻지 못해 타임아웃이 발생했습니다."
        : "HikariPool의 DB 커넥션 획득 시간이 경고 기준을 넘었습니다.",
      sql: "MySQL에 customer_ref 조건의 슬로우 쿼리가 기록됐습니다.",
    }[symptomOf(log)];
    points.splice(
      0,
      points.length,
      {
        text: "확인된 사실 · " + change.date + "에 " + change.raw,
        refs: ref(change),
      },
      { text: log.date + "에 " + observed, refs: ref(log) },
    );
    if (doc)
      points.push({
        text:
          "과거 사례 · " +
          doc.date +
          " 보고서에는 비인덱스 조회로 연결 점유가 길어진 사례가 있습니다. 두 사건의 동일성은 확인되지 않았습니다.",
        refs: ref(doc),
      });
    points.push({
      text: "추정 원인 · v2.4.0에서 추가한 customer_ref 조건이 지연에 영향을 줬을 수 있습니다. 시간 순서만으로 인과관계를 확정할 수 없습니다.",
      refs: [...ref(change), ...ref(log)],
    });
    adviceText =
      "배포 전후의 실행 계획과 쿼리 p95, 요청량, 풀 대기 시간을 대조하세요. 이 예제에는 현재 운영 환경의 실시간 지표가 없습니다.";
    if (plan.pending.includes("deploymentOutcome")) summary = "확인한 배포 기록과 롤백 판단에 필요한 자료";
    if (plan.pending.includes("schema")) summary = "쿼리 관측과 인덱스 확인 범위";
    if (plan.pending.includes("onset")) summary = "로그에서 확인한 시각과 최초 발생 여부";
    if (plan.audience || plan.prevention) {
      points.splice(0, points.length, {text: log.date + "에 " + observed, refs: ref(log)});
      const adviceParts = [];
      if (plan.audience) {
        summary = "주문 장애 예제에 대한 고객 안내 초안";
        adviceParts.push("고객 안내 초안 · 주문 처리 중 불편을 겪으셨다면 먼저 주문 내역을 확인해 주세요. 처리 상태가 불분명하면 다시 주문하기 전에 고객센터로 문의해 주세요. 현재 정상화나 개별 주문 성공 여부는 이 예제로 확인할 수 없습니다.");
      }
      if (plan.prevention) {
        summary = plan.audience ? "고객 안내와 재발 방지 점검" : "재발 방지 점검 제안";
        adviceParts.push("재발 방지 제안 · 배포 전 개발팀은 대표 주문 조회의 실행 계획과 응답 시간을 이전 버전과 비교하세요. 배포 후 운영팀은 풀 대기 시간과 오류율을 함께 관찰하세요. 실제 시행한 조치는 확인되지 않았습니다.");
      }
      adviceText = adviceParts.join(" ");
    }
  } else {
    if (
      src.length !== 2 ||
      src.some(
        (s) => !s.key.startsWith("doc:") || !s.raw.startsWith("근본 원인"),
      ) ||
      new Set(src.map((s) => s.key.split(":")[1])).size !== 2
    )
      return stop();
    summary = "과거 보고서 두 건의 원인 비교";
    if (plan.kind === "reports") {
      const a =
        src.findIndex(
          (s) =>
            s.key.includes(poolDoc) &&
            /풀스캔/.test(s.raw) &&
            /고갈/.test(s.raw),
        ) + 1;
      const b =
        src.findIndex(
          (s) =>
            s.key.includes(cacheDoc) &&
            /중복 DB 조회/.test(s.raw) &&
            /고갈/.test(s.raw),
        ) + 1;
      if (!a || !b) return stop();
      points.splice(
        0,
        points.length,
        {
          text: "공통점 · 두 사건 모두 DB 커넥션이 고갈돼 다른 요청까지 영향을 받았습니다.",
          refs: [a, b],
        },
        {
          text: "차이점 · 2025년 11월 14일에는 비인덱스 컬럼 조회 → 풀스캔 → 연결 장기 점유 → 풀 고갈 순이었습니다.",
          refs: [a],
        },
        {
          text: "2025년 1월 17일에는 캐시 재시작 → 같은 키의 중복 DB 조회 폭증 → 연결 고갈 순이었습니다. 캐시가 먼저였다는 근거는 이 사례에만 있습니다.",
          refs: [b],
        },
      );
    }
    adviceText =
      "두 보고서는 서로 다른 사건입니다. 현재 장애의 순서는 같은 시간대의 관측값으로 확인해야 합니다.";
  }
  for (const key of plan.pending) {
    const [why, next, ask] = advice[key];
    points.push({ text: "판단 보류 · " + why, refs: [] });
    adviceText += " " + next;
    followUp = ask;
  }
  // Preserve draft diagnostics when replacing the worker's answer with
  // the independent final evidence check. Never use a self-rating as proof.
  const validation = r.steps.find(s => s.tool === "verify")?.data?.validation;
  const draft = validation?.draftReview;
  const extra = validation
    ? " · MCP 검증 " + validation.validatedCalls + "건 · 재검색 " + validation.retrievalRetries + "회" +
      (draft ? " · AI 초안 검토 " + (draft.unavailable ? "판단 보류" : draft.reason) : "")
    : "";
  const partial = plan.pending.length > 0;
  const steps = [
    ...r.steps.filter((s) => s.tool !== "verify"),
    {
      tool: "rank",
      title: "검색 결과 선별",
      detail: "서비스·시각·증상과 원문 대조",
      ms: null,
      data: {
        selected: src.map((s) => s.key),
        tasks: [plan.kind, ...plan.pending],
      },
    },
    {
      tool: "verify",
      title: "질문과 근거 대조",
      detail: (partial ? "일부 확인 · 미확인 항목 보류" : "원문과 인용 확인") + extra,
      ms: r.timings?.verifyMs ?? null,
      data: { query: plan.query, answer: points, unresolved: plan.pending, ...(validation ? {validation} : {}) },
    },
  ];
  return {
    ...r,
    steps,
    summary,
    points,
    partial,
    advice: adviceText,
    followUp,
  };
}
