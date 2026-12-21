import { assess, reconcile, hold } from "./quality.mjs";
import { decide } from "./policy.mjs";
import { logIndex25 } from "./index25.mjs";

// Detect requested outputs on the original wording, before recall expansion adds terms.
// Always run domain, time, contradiction, status and request-ID checks on the full scope.
export function plan25(question, security) {
  const raw = question
    .normalize("NFKC")
    .replace(/\s*\((?:개발자 테스트|운영 점검 [A-H])\)\s*$/, "");
  const q = raw.toLowerCase().replace(/\s/g, "");
  const order = /주문|오더|orders?/.test(q);
  const gateway = /게이트웨이|gateway|프록시|중계기/.test(q);
  const pool = /커넥션|연결풀|db풀|hikari|connectionpool/.test(q);
  const mixed =
    order &&
    pool &&
    /결제연동/.test(q) &&
    /인지|아니면|각각|구분|비교/.test(q) &&
    !/결제(?:연동)?(?:서비스|api|서버|시스템)/.test(q);
  const gap =
    /(배포|릴리스|출시)/.test(q) &&
    /첫|최초|처음|까지|간격|경과|얼마나|몇분/.test(q);
  // A style constraint negates jargon, not the incident. Preserve any separate denial.
  const restored =
    /정상(?:상태)?(?:으로|을|이|로)(?:다시)?(?:돌아|회복|복귀|되)|(?:장애|지연|오류|문제)(?:가|이|는|은)?(?:해소|끝나|끝난|종료|풀린|사라진)/.test(
      q,
    );
  let scoped = raw.replace(
    /(?:전문|기술|어려운)?\s*(?:용어|은어|약어|전문어)\s*(?:를|을)?\s*없이/g,
    " 쉽게 ",
  );
  if (restored) scoped += " 복구";
  if (gateway)
    scoped = scoped.replace(
      /(^|\s)(?:뒷단|뒤쪽|후단|상류|업스트림)\s*(?:서버|서비스)/g,
      "$1연동 대상",
    );
  if (mixed) scoped = scoped.replace(/결제\s*연동/g, "외부 연동");
  if (gap && !/복구|정상화|지속/.test(q))
    scoped = scoped.replace(/몇\s*분/g, "경과 시간");
  const plan = decide(assess, scoped, security, true);
  if (plan.kind !== "order" || plan.hold || security) return plan;
  if (
    /\b(?:payment|shipping|recommendation|inventory|delivery|analytics|billing|model|auth|images?|catalog|token|password)[ _-]*(?:api|service|server)?\b/i.test(
      raw,
    )
  )
    return { hold: hold("other") };
  const target =
    order || pool || plan.symptom === "gateway" || plan.symptom === "sql";
  if (!target) return plan;
  const recovery = restored || /정상화|복구|지속시간|얼마나오래/.test(q);
  if (
    recovery &&
    !/원인|증거|배포|조회기록|장애로그|언제부터|시작|처음|최초/.test(q)
  ) {
    return { hold: hold("recoveryWindow") };
  }
  const intent = {
    why: /5whys?|fivewhys?|다섯번|다섯단계|왜를?5번/.test(q),
    timeline:
      gap ||
      /발생순|시간순|시각순|타임라인|경위|선후|최초|첫(?!화면)|처음|몇시부터|먼저|시작|언제부터|순서/.test(
        q,
      ),
    gap,
    pool,
    mixed,
    last: /마지막|최종시각/.test(q),
    impact:
      order &&
      /영향범위|피해규모|영향규모|어떤영향|사용자가본|고객이본|사용자는어떤|몇명/.test(
        q,
      ),
    simple:
      /쉽게|쉬운|비전공|비개발|개발자가아|어려운말|(?:용어|은어|약어|전문어)(?:를|을)?없이|무슨뜻|504(?:오류|에러|코드)?(?:가|는|란|의|이)?(?:뭐|뜻|의미)/.test(
        q,
      ),
    prevent:
      plan.prevention || /재발|또.{0,12}(?:않|막)|방지|예방|사전점검/.test(q),
    history: /과거|예전|이전|보고서|재발|전에도/.test(q),
    compare:
      /과거|예전|이전|보고서|재발/.test(q) &&
      /비교|차이|공통|대조|재발/.test(q),
    gateway:
      plan.symptom === "gateway" &&
      /연동|자체|뒤쪽|뒷단|후단|상류|어디|누구|서버|서비스문제/.test(q),
  };
  // Never promote a non-504 request number into the gateway path.
  if (plan.pending.includes("identifier") || plan.time.times.some((m) => m[3]))
    return plan;
  if (plan.pending.includes("onset") && intent.timeline)
    plan.pending = plan.pending.filter((v) => v !== "onset");
  if (
    intent.compare ||
    intent.mixed ||
    intent.impact ||
    intent.timeline ||
    intent.why ||
    intent.simple ||
    intent.prevent ||
    intent.gateway ||
    recovery ||
    pool
  ) {
    const symptom = plan.symptom || (pool ? "pool" : "sql");
    plan.query =
      "주문 서비스 " +
      {
        gateway: "게이트웨이 504",
        pool: "HikariPool",
        sql: "customer_ref slow query",
      }[symptom] +
      " 장애 원인 조사 · 배포 이력과 로그";
    plan.symptom = symptom;
  }
  return { ...plan, intent };
}

// Match by source fields, never infer from a log ID or a scenario answer key.
const eventRules25 = [
  [
    "sql",
    "mysql",
    "WARN",
    "slowlog",
    /Slow query:.*orders.*customer_ref/i,
    "주문 조회가 오래 걸렸습니다.",
  ],
  [
    "warn",
    "order-service",
    "WARN",
    "db-pool",
    /HikariPool.*acquisition time.*exceeds/i,
    "DB 연결을 빌리는 시간이 경고 기준을 넘었습니다.",
  ],
  [
    "timeout",
    "order-service",
    "ERROR",
    "db-pool",
    /HikariPool.*not available.*timed out/i,
    "DB 연결 획득에 실패했습니다.",
  ],
  [
    "failed",
    "order-service",
    "ERROR",
    "api",
    /Failed to fetch order.*SQLTransientConnectionException/,
    "주문 조회가 연결 오류로 실패했습니다.",
  ],
  [
    "gateway",
    "api-gateway",
    "ERROR",
    "proxy",
    /Upstream timeout: order-service.*504/,
    "게이트웨이가 주문 응답을 기다리다 504를 반환했습니다.",
  ],
  [
    "circuit",
    "api-gateway",
    "WARN",
    "circuit",
    /Circuit breaker OPEN for order-service/,
    "주문 서비스로 보내는 요청의 차단기가 열렸습니다.",
  ],
];
const eventCache25 = new Map();
const families25 = Object.create(null);
for (const [id, ts, service, level, component, message] of logIndex25.rows) {
  const rule = eventRules25.find(
    ([, s, l, c, re]) =>
      service === s && level === l && component === c && re.test(message),
  );
  if (
    !rule ||
    Date.parse(ts) < Date.parse(logIndex25.start) ||
    Date.parse(ts) >= Date.parse(logIndex25.end)
  )
    continue;
  const record = { id, ts, service, level, component, message };
  const event = { record, rule, clock: ts.slice(11, 19) };
  eventCache25.set(id, event);
  (families25[rule[0]] ??= []).push(event);
}
for (const rows of Object.values(families25))
  rows.sort((a, b) => a.record.ts.localeCompare(b.record.ts));
function eventSource25(e) {
  const r = e.record;
  return {
    key: "log:" + r.id,
    kind: "로그",
    title: r.service + " · " + r.level + " · log:" + r.id,
    source: logIndex25.scenario + "/logs · 예제 색인",
    date: r.ts.slice(0, 10) + " " + e.clock + " KST",
    raw: r.message,
    record: r,
  };
}
function matchesIndex25(r, change, log) {
  if (r.revision !== logIndex25.revision || !change?.record || !log?.record)
    return false;
  const d = change.record;
  if (
    !logIndex25.deploys.some(
      ([id, ts, service, kind, description]) =>
        id === d.id &&
        ts === d.ts &&
        service === d.service &&
        kind === d.kind &&
        description === change.raw &&
        description === d.description,
    )
  )
    return false;
  const same = (row) => {
    const entry = eventCache25.get(row.id);
    return (
      !!entry &&
      Object.entries(entry.record).every(([key, value]) => row[key] === value)
    );
  };
  return (
    same(log.record) &&
    log.raw === log.record.message &&
    r.steps
      .filter((t) => t.tool === "search_logs")
      .every((t) => t.data.output.every(same))
  );
}
export function finish25(plan, raw) {
  const checked = reconcile(plan, raw);
  const i = plan.intent;
  if (!i || checked.status !== "answered") return checked;
  const change = checked.sources.find((s) => s.key.startsWith("change:"));
  const anchor = checked.sources.find((s) => s.key.startsWith("log:"));
  const previous = checked.sources.find((s) => s.key.startsWith("doc:"));
  const enrich =
    i.why ||
    i.timeline ||
    i.pool ||
    i.mixed ||
    i.gateway ||
    i.impact ||
    i.compare ||
    i.simple ||
    i.prevent;
  // Do not attach an index from another worker version, service or dataset.
  if (!matchesIndex25(raw, change, anchor)) {
    if (!enrich) return checked;
    return hold("evidence", raw);
  }
  const events = Object.values(families25)
    .map((group) => group[0])
    .sort((a, b) => a.record.ts.localeCompare(b.record.ts));
  const byName = Object.fromEntries(
    events.map((e) => [e.rule[0], eventSource25(e)]),
  );
  const { sql, warn, timeout, failed, gateway } = byName;
  if (!sql || !warn || !timeout || !failed || !gateway)
    return hold("evidence", raw);
  const sources = [],
    points = [],
    notes = [],
    pending = [];
  let summary = checked.summary;
  const cite = (s) => {
    if (!s) throw Error("Missing source");
    const j = sources.findIndex((t) => t.key === s.key);
    return j < 0 ? sources.push(s) : j + 1;
  };
  const add = (text, ...support) =>
    points.push({ text, refs: [...new Set(support.map(cite))] });
  const time = (s) => s.record.ts.slice(11, 19);
  const observed = (e) =>
    add(e.clock + " · " + e.record.level + " · " + e.rule[5], eventSource25(e));
  const explain = (k) => observed(families25[k][0]);
  const trace = () => {
    for (const e of events) observed(e);
  };
  const elapsed = (s) => {
    const seconds = Math.floor(
      (Date.parse(s.record.ts) - Date.parse(change.record.ts)) / 1000,
    );
    return Math.floor(seconds / 60) + "분 " + (seconds % 60) + "초";
  };
  const showGap = i.gap || plan.pending.includes("deploymentOutcome");
  if (i.why) {
    summary = "5 Whys · 주문 응답이 늦어진 경로";
    add(
      "1. 왜 504가 나왔나요? 게이트웨이가 주문 서버의 응답을 기다리다 제한 시간을 넘겼습니다.",
      gateway,
    );
    add(
      "2. 왜 주문 응답이 늦어졌을까요? 주문 조회에서 DB 연결 오류가 먼저 관측됐습니다. 같은 요청인지는 확인되지 않았습니다.",
      failed,
      gateway,
    );
    add(
      "3. 왜 연결 오류가 났을까요? DB 연결 대기 경고 뒤 연결을 얻지 못한 오류가 기록됐습니다.",
      warn,
      timeout,
    );
    add(
      "4. 왜 연결이 부족했을까요? 가설 · 느린 주문 조회가 연결을 오래 점유했을 수 있습니다. 풀 사용률 확인이 필요합니다.",
      sql,
      timeout,
    );
    add(
      "5. 왜 조회가 느렸을까요? 가설 · 배포에서 추가한 조회 조건이 느린 쿼리에도 보입니다. 실행 계획 없이 인덱스 문제로 확정할 수 없습니다.",
      change,
      sql,
    );
    notes.push(
      "같은 요청의 추적 ID로 경로를 대조한 뒤 배포 전후 실행 계획과 연결 점유 시간을 확인하세요.",
    );
  }
  if (i.timeline) {
    if (!i.why) summary = "주문 장애 타임라인 · 7월 3일 14:00~14:15 KST";
    if (!i.pool || i.gap || i.why || i.gateway || plan.symptom === "gateway") {
      add(time(change) + " · 직전 배포 · " + change.raw, change);
      trace();
    } else {
      explain("warn");
      explain("timeout");
    }
    if (i.last) {
      const end = (
        i.pool && plan.symptom !== "gateway"
          ? families25.timeout
          : families25.gateway
      ).at(-1);
      add(
        end.clock +
          " · 조회 구간의 마지막 " +
          (end.rule[0] === "timeout" ? "DB 연결 획득 실패" : "504") +
          "입니다. 이 시각은 복구 시각이 아닙니다.",
        eventSource25(end),
      );
    }
    notes.push(
      "로그는 종류별 첫 관측 시각을 기준으로 정리했습니다. 수집 구간 밖의 최초 발생과 인과관계는 확정할 수 없습니다.",
    );
  }
  if (showGap) {
    if (!i.timeline) add(time(change) + " · 직전 배포 · " + change.raw, change);
    const first = i.gap && plan.symptom !== "gateway" ? timeout : gateway;
    add(
      "배포 " +
        time(change) +
        "부터 조회 구간의 첫 " +
        (first === timeout ? "주문 DB 연결 오류" : "504") +
        " " +
        time(first) +
        "까지 " +
        elapsed(first) +
        "입니다. 시간 순서만으로 배포가 원인이라고 단정할 수 없습니다.",
      change,
      first,
    );
    if (!i.why && !i.timeline) summary = "직전 변경과 확인 가능한 영향 범위";
  }
  if (i.pool && !i.timeline && !i.why && !i.compare) {
    summary = "주문 DB 연결 풀 · 경고와 실제 획득 실패";
    explain("warn");
    explain("timeout");
  }
  if (i.pool && !i.why && !i.compare) {
    add(
      "경고 " +
        families25.warn.length +
        "건과 연결 획득 실패 " +
        families25.timeout.length +
        "건이 다릅니다. 오류는 대기 한도를 넘긴 기록입니다.",
      warn,
      timeout,
    );
    notes.push(
      "같은 구간의 풀 최대 크기, 사용 중인 연결 수와 대기 요청 수를 대조하세요.",
    );
  }
  if (i.mixed) {
    pending.push("external");
    add(
      "판단 보류 · 결제 연동 로그가 없어 외부 지연과 DB 문제 중 어느 쪽이 발단인지 확정할 수 없습니다.",
    );
    notes.push("결제 호출과 DB 연결 대기를 동일한 요청 ID로 비교하세요.");
  }
  if (i.gateway && !i.why) {
    if (!i.timeline) summary = "주문 서버에서 먼저 연결 실패가 관측됐습니다";
    add(
      time(timeout) +
        " 주문 DB 연결 실패 뒤 " +
        time(gateway) +
        " 게이트웨이가 주문 응답을 기다리다 504를 냈습니다. 게이트웨이 자체 결함으로 단정할 수 없습니다.",
      timeout,
      gateway,
    );
    notes.push("요청별 전달 시각과 주문 서버의 응답 시각을 맞춰 보세요.");
  }
  if (i.impact) {
    summary = "관측된 주문 오류와 고객 영향 범위";
    add(
      "게이트웨이에 주문 요청 504가 " +
        families25.gateway.length +
        "건 기록됐습니다. 같은 고객의 재시도가 섞일 수 있습니다.",
      gateway,
    );
    pending.push("impact");
    add(
      "판단 보류 · 고객 화면에 표시된 메시지, 고유 피해 인원과 주문 성공 여부는 확인할 수 없습니다.",
    );
    notes.push("중복을 제외한 주문 처리 결과와 화면 오류 집계를 비교하세요.");
  }
  if (i.simple) {
    if (!i.why && !i.timeline)
      summary = "주문 처리가 늦어져 응답을 기다리던 쪽에서 시간이 초과됐어요";
    add(
      "504는 중간 서버가 뒤쪽 서버의 답을 기다리다 정해진 시간이 지나 보낸 오류예요. 주문이 취소됐다는 뜻은 아니에요.",
      gateway,
    );
    add(
      "주문 정보를 찾는 작업이 길어졌고, 다른 주문이 쓸 연결을 제때 얻지 못한 기록도 있어요. 두 현상이 직접 이어졌는지는 더 확인해야 해요.",
      sql,
      timeout,
    );
    notes.push(
      "느린 주문 조회가 늘어난 때와 연결을 기다린 때가 겹치는지 확인하세요.",
    );
  }
  if (i.compare && !previous) {
    pending.push("comparison");
    add("판단 보류 · 대조할 과거 보고서의 원문을 확인할 수 없습니다.");
  }
  if (i.compare && previous) {
    if (!i.why && !i.timeline)
      summary = "과거 보고서와 7월 주문 장애의 공통점과 차이";
    add(
      "공통점 · 느린 조회와 연결 부족 징후가 두 사건 모두에 나타납니다.",
      previous,
      sql,
      timeout,
    );
    add(
      "차이 · 과거 보고서는 인덱스가 없는 조회를 원인으로 기록했습니다. 7월에는 같은 원인인지 실행 계획으로 검증해야 합니다.",
      previous,
      sql,
    );
    const h = logIndex25.history;
    if (previous.key.startsWith("doc:" + h.doc + ":")) {
      const action = {
        key: "doc:" + h.doc + ":actions",
        title: h.section,
        source: h.doc,
        raw: h.text,
        date: previous.date,
        kind: "보고서",
        link:
          "https://github.com/sokldjs554/five-whys-agent/blob/" +
          logIndex25.revision +
          "/src/fivewhys/data/postmortems/" +
          h.doc +
          ".md",
      };
      add(
        "과거 조치 · " +
          h.text
            .split("\n")
            .filter((l) => l.startsWith("- [완료]"))
            .map((l) => l.slice(7))
            .join(", ") +
          ". 7월 배포 환경의 적용 여부는 확인되지 않았습니다.",
        action,
        change,
      );
    }
    notes.push("현재 스키마와 경보 설정을 과거 조치 목록에 대조하세요.");
  }
  if (i.prevent) {
    if (!i.compare && !i.timeline && !i.why)
      summary = "주문 지연 재발 방지 점검";
    add(
      "배포 전 · 개발팀은 바뀐 주문 조회 조건에서 응답 시간과 실행 계획을 비교하세요.",
      change,
      sql,
    );
    add(
      "배포 후 · 운영팀은 DB 연결 대기가 증가할 때 경보가 오는지 점검하고 중단 기준을 정하세요.",
      warn,
      timeout,
    );
    notes.push(
      "제안한 작업의 담당자와 검증 일정을 정하세요. 실제 완료 여부는 별도 확인이 필요합니다.",
    );
  }
  if (plan.audience || points.length === 0) {
    for (const p of checked.points) {
      if (!p.refs.length) continue;
      if (
        !i.history &&
        p.refs.some((n) => checked.sources[n - 1].key.startsWith("doc:"))
      )
        continue;
      add(p.text, ...p.refs.map((n) => checked.sources[n - 1]));
    }
    notes.push(checked.advice);
  }
  for (const p of checked.points)
    if (!p.refs.length && p.text.startsWith("판단 보류")) add(p.text);
  if (plan.pending.length && !notes.includes(checked.advice))
    notes.push(checked.advice);
  if (!notes.length) notes.push("배포 전후의 지연과 오류율을 비교하세요.");
  const unresolved = [...plan.pending, ...pending];
  const steps = checked.steps.filter(
    (s) => !["verify", "rank"].includes(s.tool),
  );
  const selected = sources.map((s) => s.key);
  const used = Object.entries(families25).filter(([, a]) =>
    a.some((e) => selected.includes("log:" + e.record.id)),
  );
  steps.push({
    tool: "scenario_index",
    title: "예제 로그 교차 확인",
    detail: "같은 버전의 합성 로그 색인 · KST 기준",
    ms: null,
    data: {
      scenario: logIndex25.scenario,
      revision: logIndex25.revision,
      start: logIndex25.start,
      endExclusive: logIndex25.end,
      groups: used.map(([name, g]) => ({
        name,
        count: g.length,
        first: g[0].record.ts,
        ids: g.map((e) => e.record.id),
      })),
      output: sources
        .filter((s) => s.key.startsWith("log:"))
        .map((s) => s.record),
      selected,
    },
  });
  const verify = checked.steps.at(-1);
  steps.push({
    ...verify,
    detail:
      (unresolved.length ? "일부 확인 · " : "") +
      "원문과 인용 대조 · " +
      selected.length +
      "건" +
      (verify.detail.includes(" · MCP")
        ? verify.detail.slice(verify.detail.indexOf(" · MCP"))
        : ""),
    data: { ...verify.data, answer: points, unresolved },
  });
  return {
    ...checked,
    steps,
    summary,
    points,
    sources,
    partial: !!unresolved.length,
    advice: notes.join(" "),
  };
}
