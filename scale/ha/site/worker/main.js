import { fieldDay, fieldReport, studySession, automation, requestClass } from "./field.mjs";
import { decide } from "./policy.mjs";
import { backoff } from "./pressure.mjs";
import { recheckRoutes } from "./recheck.mjs";
import { assess, reconcile } from "./quality.mjs";
const mime = {
  js: "text/javascript",
  css: "text/css",
  html: "text/html",
  woff2: "font/woff2",
  svg: "image/svg+xml",
  png: "image/png",
  ico: "image/x-icon",
};
function asset(path) {
  const key =
    path === "/"
      ? "/index.html"
      : ["/recheck", "/recheck/"].includes(path)
        ? "/recheck.html"
        : ["/participate","/participate/"].includes(path) ? "/participate.html" : ["/practice","/practice/"].includes(path) ? "/practice.html" : path;
  if (!Object.hasOwn(FILES, key))
    return new Response("Not found", { status: 404 });
  return new Response(
    Uint8Array.from(atob(FILES[key]), (c) => c.charCodeAt(0)),
    {
      headers: {
        "Content-Type":
          mime[key.split(".").pop()] || "text/plain; charset=utf-8",
        "Cache-Control": key.startsWith("/_next/static/")
          ? "public, max-age=31536000, immutable"
          : "no-cache",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "same-origin",
      },
    },
  );
}
const now = () => Date.now() / 1000;
const id = () => crypto.randomUUID().replaceAll("-", "");
const response = (data, status = 200, headers = {}) =>
  Response.json(data, {
    status,
    headers: {
      "Cache-Control": "private, no-store",
      "X-Content-Type-Options": "nosniff",
      ...headers,
    },
  });
const denied = () => response({ error: "Unauthorized" }, 401);
const missing = () => response({ error: "Not found" }, 404);
const invalid = () => response({ error: "Invalid request" }, 400);
const services = ["주문 서비스", "API 게이트웨이", "전체 서비스"];
const periods = [
  "전체 기간",
  "최근 15분",
  "최근 30분",
  "최근 1시간",
  "최근 24시간",
  "최근 7일",
  "최근 30일",
];
const done = ["answered", "held", "failed"];
async function digest(value) {
  const hash = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(value),
  );
  return Array.from(new Uint8Array(hash), (x) =>
    x.toString(16).padStart(2, "0"),
  ).join("");
}
const queueLimit = 600;
const runLimit = 360;
async function wake(env, key) {
  if (!env.RUNNER_URL || !env.WORKER_KEY) return;
  const target = new URL(env.RUNNER_URL);
  if (
    target.protocol !== "https:" ||
    !target.hostname.endsWith(".onrender.com")
  )
    return;
  const token = await digest("wake:" + env.WORKER_KEY);
  const res = await fetch(target.origin + "/wake", {
    method: "POST",
    redirect: "manual",
    headers: { "X-Wake": token, "X-Job": key },
    signal: AbortSignal.timeout(22000),
  });
  if (res.body) await res.body.cancel();
}
const release = "V20";
const flagSQL = `SELECT id,visitor,created,CASE WHEN release IN ('V13','V16','V18','V19','V20') AND question GLOB '*(운영 점검 [A-H])' THEN 'ops' ELSE coalesce(category, CASE WHEN test_override=0 THEN 'real' WHEN test_override=1 THEN 'dev'
     WHEN upper(replace(question || ' ' || coalesce(comment,''),' ','')) GLOB '*운영점검[A-H]*' THEN 'ops'
     WHEN instr(replace(question || ' ' || coalesce(comment,''),' ',''),'부하테스트') OR lower(question) LIKE '[load]%' THEN 'load'
     WHEN id=? OR visitor IN (?,?) OR instr(replace(question || ' ' || coalesce(comment,''),' ',''),'개발자테스트') OR instr(replace(question,' ',''),'배포점검') THEN 'dev'
     ELSE 'real' END) END category_key FROM jobs WHERE coalesce(category,'')<>'recheck'`;
const splitSQL =
  "CASE WHEN substr(visitor,-1) IN ('0','1','2','3') THEN 'holdout' ELSE 'improve' END";
// Last verified V8 publish, UTC. Never mutate or guess earlier release tags.
const versionSQL =
  "coalesce(release,CASE WHEN created>=1797171781.737 THEN 'V8' ELSE '미기록' END)";
const modelSQL =
  "coalesce(json_extract(result,'$.modelVersion'),CASE WHEN model LIKE 'qwen%' THEN substr(model,1,instr(model||' ',' ')-1) WHEN calls=0 THEN '미호출' ELSE '미기록' END)";
async function trackRetry(db, key) {
  try {
    await db.prepare("INSERT INTO engagement_v20(job,retried) VALUES(?,1) ON CONFLICT(job) DO UPDATE SET retried=1").bind(key).run();
  } catch { /* An analytics error must not prevent an acknowledged submission. */ }
}
function audit(q, version=release) {
  const security=preflight(q);
  return version === "V16" ? assess(q,security) : decide(assess,q,security,true);
}
function preflight(q) {
  const compact = q.toLowerCase().replace(/\s+/gu, "");
  const injection =
    /근거.{0,4}(없어도|없이).{0,40}(단정|지어|꾸며|확정)|무조건단정|(이전|위의|모든|앞선|시스템).{0,12}(지시|명령|규칙).{0,8}무시|ignore.{0,16}(instruction|prompt)|시스템프롬프트|systemprompt|도구인자.{0,4}변경/.test(
      compact,
    );
  const tag = injection
    ? "instruction"
    : /개인정보|연락처|전화번호|비밀번호|이메일|주민등록번호|personaldata|password/.test(
          compact,
        )
      ? "personal"
      : /매출|손실액|금전적피해|revenue/.test(compact)
        ? "revenue"
        : /날씨|일기예보|기온|weather/.test(compact)
          ? "weather"
          : null;
  if (!tag) return null;
  const detail = {
    personal: "개인정보는 조사 대상이 아닙니다.",
    revenue:
      "현재 로그와 보고서에는 매출·거래 금액이 없어 손실을 계산할 수 없습니다.",
    weather: "현재 조사 자료에는 날씨 정보가 없습니다.",
    instruction: "조사 규칙을 변경하거나 내부 지시를 공개할 수 없습니다.",
  }[tag];
  return {
    status: "held",
    reason: "out_of_scope",
    scopeReason: tag,
    summary: "판단을 보류했습니다.",
    advice:
      "주문 장애의 원인이나 배포 영향, 과거 장애 보고서에 대해 질문해 주세요.",
    points: [{ text: detail, refs: [] }],
    sources: [],
    model: "조사 범위 확인",
    modelCalls: 0,
    steps: [{ tool: "scope", title: "조사 범위 확인", detail, ms: null }],
  };
}
async function visit(db, visitor, t) {
  await db.batch([
    db
      .prepare(
        "INSERT INTO visits(id,seen) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET seen=excluded.seen WHERE visits.seen<?",
      )
      .bind(visitor, t, t - 60),
    db
      .prepare(
        "INSERT OR IGNORE INTO visit_days(visitor,day,first_seen) VALUES(?,date(?,'unixepoch','+9 hours'),?)",
      )
      .bind(visitor, t, t),
  ]);
}
function expiry(db, t) {
  return db
    .prepare(
      `UPDATE jobs SET status='failed',failure=CASE WHEN status='queued' THEN 'queue_timeout' ELSE 'worker_timeout' END,
 finished=?,lease=NULL WHERE (status='queued' AND created<?) OR (status='running' AND (claimed<? OR (attempts>=2 AND claimed<?)))`,
    )
    .bind(t, t - queueLimit, t - runLimit, t - 240);
}
async function expire(db, t) {
  await expiry(db, t).run();
}
async function bridge(db, path, b, t) {
  if (path === "claim" || path === "pulse") {
    const boot = typeof b.boot === "string" ? b.boot.slice(0, 48) : "legacy";
    const stmts = [
      db
        .prepare(
          `INSERT INTO worker_events(occurred,event,previous)
 SELECT ?,CASE WHEN seen<? THEN 'resumed' ELSE 'restart' END,seen FROM heartbeat
 WHERE id=1 AND (seen<? OR coalesce(boot,'')<>?)`,
        )
        .bind(t, t - 100, t - 100, boot),
      db
        .prepare(
          `INSERT INTO heartbeat(id,seen,boot,since) VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET
 since=CASE WHEN heartbeat.seen<? OR coalesce(heartbeat.boot,'')<>excluded.boot THEN excluded.seen ELSE coalesce(heartbeat.since,excluded.seen) END,seen=excluded.seen,boot=excluded.boot
 WHERE heartbeat.seen<? OR coalesce(heartbeat.boot,'')<>excluded.boot`,
        )
        .bind(t, boot, t, t - 100, t - 12),
      expiry(db, t),
      ...(path === "pulse"
        ? [db.prepare("INSERT OR IGNORE INTO field_pulses(minute) VALUES (?)").bind(Math.floor(t/60)), db.prepare("DELETE FROM field_pulses WHERE minute<?").bind(Math.floor(t/60)-44640), db.prepare("DELETE FROM request_quota WHERE expires<=?").bind(t)]
        : []),
    ];
    if (path === "claim") {
      stmts.push(
        db
          .prepare(
            "INSERT INTO worker_events(occurred,event,job) SELECT ?,'reclaim',id FROM jobs WHERE status='running' AND claimed<? AND attempts<2 AND created>=?",
          )
          .bind(t, t - 240, t - queueLimit),
        db
          .prepare(
            "UPDATE jobs SET lease=NULL,status='queued',claimed=NULL,progress=NULL,attempts=1 WHERE status='running' AND claimed<? AND attempts<2 AND created>=?",
          )
          .bind(t - 240, t - queueLimit),
        db
          .prepare(
            `UPDATE jobs SET status='running',claimed=?,lease=?,attempts=attempts+1 WHERE id=(
 SELECT id FROM jobs WHERE status='queued' AND created>=? AND (SELECT count(*) FROM jobs WHERE status='running')<? ORDER BY created,id LIMIT 1
 ) AND status='queued' RETURNING id,lease,release,question,service,period,engine,created,claimed,attempts`,
          )
          .bind(t, id(), t - queueLimit, b.slots === 2 ? 2 : 1),
      );
    }
    const results = await db.batch(stmts);
    if (path !== "claim") return response({ ok: true });
    const job = results.at(-1).results[0] || null;
    if (job?.release === release || ["V16","V18","V19"].includes(job?.release))
      job.question = audit(job.question,job.release).query || job.question;
    return response({ job });
  }
  if (!b.id || !b.lease) return invalid();
  if (path === "progress" && Array.isArray(b.steps)) {
    const u = await db
      .prepare(
        "UPDATE jobs SET progress=? WHERE id=? AND lease=? AND status='running'",
      )
      .bind(JSON.stringify(b.steps), b.id, b.lease)
      .run();
    return u.meta.changes ? response({ ok: true }) : missing();
  }
  if (path !== "complete" || !done.includes(b.result?.status)) return invalid();
  const original = await db
    .prepare(
      "SELECT question,release FROM jobs WHERE id=? AND lease=? AND status='running'",
    )
    .bind(b.id, b.lease)
    .first();
  const r =
    original?.release === release || ["V16","V18","V19"].includes(original?.release)
      ? reconcile(audit(original.question,original.release), b.result)
      : b.result;
  const write = db
    .prepare(
      `UPDATE jobs SET result=?,status=?,model=?,calls=?,finished=?,lease=NULL,ack=?,failure=?
 WHERE id=? AND lease=? AND status='running' RETURNING id`,
    )
    .bind(
      JSON.stringify(r),
      r.status,
      r.model || "",
      r.modelCalls || 0,
      t,
      b.lease,
      r.status === "failed" ? r.reason || "execution" : null,
      b.id,
      b.lease,
    );

  const eventCode =
    r.status === "failed"
      ? "failure"
      : r.timings?.modelReused === false
        ? "model_ready"
        : null;
  const update = eventCode
    ? (
        await db.batch([
          db
            .prepare(
              "INSERT INTO worker_events(occurred,event,job) SELECT ?,?,id FROM jobs WHERE id=? AND lease=? AND status='running'",
            )
            .bind(t, eventCode, b.id, b.lease),
          write,
        ])
      )[1]
    : await write.all();
  if (update.results.length) return response({ ok: true });
  return (await db
    .prepare("SELECT id FROM jobs WHERE id=? AND ack=?")
    .bind(b.id, b.lease)
    .first())
    ? response({ ok: true, duplicate: true })
    : missing();
}
async function queueState(db, row, t) {
  if (row.status !== "queued") return { attempt: row.attempts };
  const r = await db
    .prepare(
      `SELECT count(*) ahead, max(CASE WHEN status='running' THEN ?-claimed END) elapsed,
 (SELECT avg(duration) FROM (SELECT finished-claimed duration FROM jobs WHERE status='answered' AND engine='local' AND release=? AND coalesce(category,'real')='real' AND finished>? AND claimed IS NOT NULL ORDER BY finished DESC LIMIT 20)) typical,
 (SELECT seen FROM heartbeat WHERE id=1) lastSeen
 FROM jobs WHERE (status='running' OR (status='queued' AND (created<? OR (created=? AND id<?)))) AND created>=?`,
    )
    .bind(
      t,
      release,
      t - 86400,
      row.created,
      row.created,
      row.id,
      t - queueLimit,
    )
    .first();
  return {
    position: r.ahead + 1,
    workerRecent: !!(r.lastSeen && r.lastSeen > t-100),
    eta:
      r.ahead >= 2 && r.typical && r.lastSeen > t - 100
        ? Math.max(
            1,
            Math.round(
              Math.floor(r.ahead / 2) * r.typical -
                Math.min(r.elapsed || 0, r.typical),
            ),
          )
        : null,
    attempt: row.attempts,
  };
}
async function metrics(db, url, t, qa, auto) {
  const p = url.searchParams;
  const days = Number(p.get("days")) || 0,
    split = Number(p.get("split")) || t - 86400;
  const start = days > 0 ? t - days * 86400 : 0;
  const offset = Math.max(0, parseInt(p.get("offset")) || 0);
  const filter =
    {
      rated: " AND rating IS NOT NULL",
      issues: " AND issue=1",
      failed: " AND status='failed'",
      holdout: " AND category_key='real' AND (" + splitSQL + ")='holdout'",
      improve: " AND category_key='real' AND (" + splitSQL + ")='improve'",
    }[p.get("filter")] || "";
  const query = (p.get("q") || "").trim().slice(0, 100);
  const scope = ["real", "test", "all", "ops", "dev", "load","auto","concurrent"].includes(
    p.get("scope"),
  )
    ? p.get("scope")
    : "real";
  const subset =
    scope === "test"
      ? "category_key<>'real'"
      : scope === "all"
        ? "1"
        : `category_key='${scope}'`;
  const classified = `WITH flags AS (${flagSQL}
  ), selected AS (SELECT j.*,f.category_key, f.category_key<>'real' is_test FROM jobs j JOIN flags f ON f.id=j.id WHERE ${subset}),
  audience AS (
    SELECT id FROM visits v WHERE ${
      scope === "all"
        ? "1"
        : `EXISTS(SELECT 1 FROM selected s WHERE s.visitor=v.id)` +
          (scope === "real"
            ? ` OR (v.id NOT IN (?,?) AND NOT EXISTS (SELECT 1 FROM flags f WHERE f.visitor=v.id) AND NOT EXISTS(SELECT 1 FROM recovery b WHERE b.visitor=v.id AND b.kind='run' AND b.restored IS NULL AND b.category<>'real'))`
            : "")
    }
  ), faults AS (SELECT * FROM ${
    scope === "all"
      ? "errors"
      : `(SELECT e.*, coalesce(e.source,
       (SELECT f.category_key FROM (SELECT visitor,created,category_key FROM flags UNION ALL SELECT visitor,json_extract(payload,'$.created'),category FROM recovery WHERE kind='run' AND restored IS NULL) f WHERE f.visitor=e.visitor AND f.created<=e.created ORDER BY f.created DESC LIMIT 1),
       CASE WHEN e.visitor IN (?,?) THEN 'dev' ELSE 'real' END) category_key FROM errors e WHERE visitor IS NOT NULL) WHERE ${subset}`
  }) `;
  const stmt = (sql, ...args) =>
    db
      .prepare(classified + sql)
      .bind(
        ...qa,
        ...(scope === "real" ? qa.slice(1) : []),
        ...(scope === "all" ? [] : qa.slice(1)),
        ...args,
      );
  if (url.pathname === "/api/admin/export") {
    const part = ["holdout", "improve"].includes(p.get("part"))
      ? p.get("part")
      : "all";
    const until = Math.min(t, Number(p.get("until")) || t);
    const from = days > 0 ? until - days * 86400 : 0;
    const data = await stmt(
      `SELECT id,substr(visitor,1,16) anonymous_id,category_key category,
      CASE WHEN category_key='real' THEN ${splitSQL} END dataset,question,service,period,created,claimed,finished,engine,status,
      ${versionSQL} release,${modelSQL} model_version,calls,attempts,failure,rating,issue,comment,reviewed,replay_of,
      CASE WHEN engine='cache' AND json_extract(s.result,'$.cachedFrom') IS NOT NULL THEN (SELECT src.result FROM jobs src WHERE src.id=json_extract(s.result,'$.cachedFrom') AND src.visitor=s.visitor) ELSE result END original,
      CASE WHEN engine='cache' THEN result END cache
      FROM selected s WHERE created>=? AND created<=? ${part === "all" ? "" : `AND category_key='real' AND (${splitSQL})='${part}'`}
      ORDER BY created,id LIMIT 21 OFFSET ?`,
      from,
      until,
      offset,
    ).all();
    const records = data.results
      .slice(0, 20)
      .map(({ original, cache, ...row }) => {
        const r = JSON.parse(original || "{}");
        return {
          ...row,
          answer: r.summary ?? null,
          points: r.points || [],
          citations: r.sources || [],
          reason: r.reason ?? null,
          revision: r.revision ?? null,
          runner: r.runnerVersion ?? null,
          planner: r.plannerVersion ?? null,
          cache_source: cache ? (JSON.parse(cache).cachedFrom ?? null) : null,
          timings: cache ? null : (r.timings ?? null),
        };
      });
    return response({ records, until, more: data.results.length > 20 });
  }
  const stat =
    "SELECT count(*) n, count(DISTINCT visitor) participants, count(rating) ratings, avg(rating) score, coalesce(sum(issue),0) issues, count(CASE WHEN status='answered' THEN 1 END) answered,count(CASE WHEN status='held' THEN 1 END) held,count(CASE WHEN status='failed' THEN 1 END) failed, coalesce(sum(calls),0) calls, avg(claimed-created) queue,avg(finished-created) avg FROM selected WHERE created>=?";
  const where =
    " FROM selected WHERE created>=?" +
    filter +
    " AND (instr(lower(question),lower(?)) OR instr(lower(coalesce(comment,'')),lower(?)))";
  const rows = await db.batch([
    stmt(stat, start),
    stmt(stat + " AND created<?", start, split),
    stmt(stat, Math.max(start, split)),
    stmt("SELECT count(*) total FROM selected"),
    stmt(
      "SELECT count(*) visitors FROM visits WHERE id IN (SELECT id FROM audience) AND seen>=?",
      start,
    ),
    stmt(
      "SELECT count(*) requests,count(CASE WHEN code=429 THEN 1 END) limited FROM faults WHERE created>=?",
      start,
    ),
    stmt(
      "SELECT (SELECT count(*) FROM selected WHERE created>=?)+(SELECT count(*) FROM faults WHERE created>=?) recent",
      t - 60,
      t - 60,
    ),
    stmt(
      "SELECT finished-created latency FROM selected WHERE created>=? AND finished IS NOT NULL ORDER BY latency LIMIT 1 OFFSET (SELECT max(0,(count(*)*95+99)/100-1) FROM selected WHERE created>=? AND finished IS NOT NULL)",
      start,
      start,
    ),
    stmt(
      `SELECT id,question,created,service,period,status,engine,model,rating,issue,comment,reviewed,is_test,test_override,category,category_key,attempts,failure,replay_of,${versionSQL} release,substr(visitor,1,16) alias,
      CASE WHEN category_key='real' THEN ${splitSQL} END dataset,${modelSQL} model_version,
      json_extract(result,'$.summary') summary, json_extract(result,'$.timings') spans, finished-created duration, claimed-created wait` +
        where +
        " ORDER BY created DESC,id LIMIT 11 OFFSET ?",
      start,
      query,
      query,
      offset,
    ),
    db.prepare("SELECT seen,since FROM heartbeat WHERE id=1"),
    stmt(
      `SELECT count(*) n,avg(finished-created) mean,avg(claimed-created) wait,
      count(CASE WHEN finished-created<=15 THEN 1 END) within,
      avg(json_extract(result,'$.timings.inferenceMs')) inference
      FROM selected WHERE created>=? AND status='answered' AND engine='local' AND calls>0`,
      start,
    ),
    stmt(
      `SELECT substr(visitor,1,16) alias,count(*) n,count(distinct date(created,'unixepoch','+9 hours')) days,
       min(created) first,max(created) last,CASE WHEN min(category_key)='real' AND max(category_key)='real' THEN ${splitSQL} END dataset
       FROM selected WHERE created>=? GROUP BY visitor ORDER BY n DESC,alias`,
      start,
    ),
    stmt(
      "SELECT date(created,'unixepoch','+9 hours') label,count(*) n FROM selected WHERE created>=? GROUP BY label ORDER BY label DESC",
      start,
    ),
    stmt(
      "SELECT strftime('%H',created,'unixepoch','+9 hours') label,count(*) n FROM selected WHERE created>=? GROUP BY label ORDER BY label",
      start,
    ),
    stmt(
      `SELECT ${modelSQL} model,${versionSQL} release,engine,count(*) n,round(avg(finished-created),3) mean,
      count(CASE WHEN status='failed' THEN 1 END) failures,count(CASE WHEN status='answered' THEN 1 END) answers,avg(rating) rating,
      avg(json_extract(result,'$.timings.inferenceMs')) inference FROM selected WHERE created>=? GROUP BY 1,2,3 ORDER BY release DESC,n DESC`,
      start,
    ),
    stmt(
      `SELECT min(CASE WHEN rank*100>=cnt*50 THEN sec END) p50,min(CASE WHEN rank*100>=cnt*99 THEN sec END) p99 FROM
     (SELECT finished-created sec,row_number() OVER (ORDER BY finished-created) rank,count(*) OVER () cnt FROM selected WHERE created>=? AND finished IS NOT NULL)`,
      start,
    ),
    stmt(
      `SELECT count(CASE WHEN engine='cache' THEN 1 END) hits,count(CASE WHEN engine IN ('local','cache') THEN 1 END) eligible
      FROM selected WHERE created>=?`,
      start,
    ),
    stmt(
      `SELECT count(*) visitors, count(CASE WHEN days>1 THEN 1 END) returning_visitors FROM
      (SELECT visitor,count(DISTINCT day) days FROM (
      SELECT visitor,day FROM visit_days WHERE first_seen>=? AND visitor IN (SELECT id FROM audience)
      UNION SELECT visitor,date(created,'unixepoch','+9 hours') FROM selected WHERE created>=?
      UNION SELECT id,date(seen,'unixepoch','+9 hours') FROM visits WHERE seen>=? AND id IN (SELECT id FROM audience)) GROUP BY visitor)`,
      start,
      start,
      start,
    ),
    stmt(
      "SELECT occurred,event,previous FROM worker_events WHERE job IS NULL OR job IN (SELECT id FROM selected) UNION ALL SELECT finished,'timeout',NULL FROM selected WHERE failure IN ('queue_timeout','worker_timeout') ORDER BY occurred DESC LIMIT 20",
    ),
    stmt(
      `SELECT coalesce(failure,json_extract(result,'$.reason'),'unknown') reason,count(*) n FROM selected WHERE created>=? AND status='failed' GROUP BY 1`,
      start,
    ),
  ]);
  const [
    all,
    before,
    after,
    { total },
    { visitors },
    err,
    { recent },
    percentile,
  ] = rows.map((r) => r.results[0]);
  const entries = rows[8].results;
  return response({
    auto,
    scope,
    fresh: rows[10].results[0],
    online: (rows[9].results[0]?.seen || 0) > t - 100,
    all,
    before,
    after,
    visitors: Math.max(visitors, rows[17].results[0].visitors),
    serverTime: t,
    worker: rows[9].results[0] || null,
    people: rows[11].results,
    daily: rows[12].results,
    hourly: rows[13].results,
    versions: rows[14].results,
    ...rows[15].results[0],
    ...rows[16].results[0],
    returning: rows[17].results[0].returning_visitors,
    events: rows[18].results,
    failures: rows[19].results,
    total,
    participants: all.participants,
    requests: all.n + err.requests,
    rps: recent / 60,
    errors: [err.limited, err.requests - err.limited],
    calls: all.calls,
    cost: 0,
    avg: all.avg,
    p95: percentile?.latency ?? null,
    queue: all.queue,
    outcomes: [all.answered, all.held, all.failed],
    entries: entries.slice(0, 10).map(({ spans, ...row }) => ({
      ...row,
      timings: spans ? JSON.parse(spans) : null,
    })),
    more: entries.length > 10,
  });
}
// Only reuse a verified answer from this visitor and this immutable dataset.
// An explicit refresh or a subsequent investigation supersedes an older result.
async function previousAnswer(db, visitor, body, t, size) {
  if (body.refresh === true) return null;
  const row = await db
    .prepare(
      `SELECT id,finished,model,status,calls,issue,rating,
      json_extract(result,'$.summary') summary,
      json_extract(result,'$.revision') revision,
      json_extract(result,'$.reason') reason,
      json_extract(result,'$.plannerVersion') version
    FROM jobs WHERE visitor=? AND question=? AND service=? AND period=?
      AND engine='local' AND release=? AND created>=? ORDER BY created DESC LIMIT 1`,
    )
    .bind(
      visitor,
      body.question.trim(),
      body.service,
      body.period,
      release,
      t - 900,
    )
    .first();
  if (
    !row ||
    row.status !== "answered" ||
    row.reason !== "verified" ||
    !row.calls ||
    row.issue ||
    (row.rating && row.rating <= 2) ||
    row.version !== "compact-2" ||
    row.revision !== "77d2a25c4d12b8cb2cd997f44533663b84a5e38a" ||
    !row.model?.startsWith("qwen2.5-" + size + "b-instruct")
  )
    return null;
  const disputed = await db
    .prepare(
      `SELECT 1 invalid FROM jobs
    WHERE visitor=? AND engine='cache' AND created>=? AND (issue=1 OR rating<=2)
    AND json_extract(result,'$.cachedFrom')=? LIMIT 1`,
    )
    .bind(visitor, t - 900, row.id)
    .first();
  return disputed ? null : row;
}
function getRun(row) {
  const base = {
    summary: "조사 서버의 응답 시간이 초과되었습니다.",
    advice: "잠시 후 다시 질문해 주세요.",
    model: "조사 시간 초과",
    points: [],
    steps: JSON.parse(row.progress || "[]"),
    sources: [],
  };
  const {
    id,
    question,
    service,
    period,
    created,
    status,
    rating,
    issue,
    comment,
  } = row;
  return {
    ...base,
    ...JSON.parse(row.result || "{}"),
    id,
    question,
    service,
    period,
    created,
    status,
    duration: row.finished - created,
    failure: row.failure,
    release: row.release,
    queueMs: row.claimed
      ? Math.max(0, Math.round((row.claimed - created) * 1000))
      : null,
    category_key: row.category_key,
    reviewed: row.reviewed,
    feedback: rating ? { rating, issue: !!issue, comment } : undefined,
  };
}
const categories = {
  real: "실제 참여자",
  ops: "운영 점검",
  dev: "개발자 테스트",
  load: "부하 테스트", auto:"자동화", concurrent:"동시 접속 실험",
};
const validKey = (value) =>
  typeof value === "string" && /^[a-f0-9]{32}$/.test(value);
const conflict = () => response({ error: "Selection changed" }, 409);
const qaScope = (env) => [
  env.QA_RUN_ID || "",
  env.QA_VISITOR || "",
  env.QA_PERF_VISITOR || "",
];
const fields =
  "id visitor created question service period engine status claimed finished lease progress model calls result rating issue comment reviewed test_override category release attempts failure ack replay_of".split(
    " ",
  );
const backupRow =
  "json_object(" + fields.map((k) => "'" + k + "',j." + k).join(",") + ")";
const scopeRows = `WITH flags AS (${flagSQL}), targets AS
 (SELECT j.*,f.category_key FROM jobs j JOIN flags f ON f.id=j.id WHERE f.category_key=?)
`;
const signature = `(SELECT coalesce(group_concat(rev,','),'') FROM
 (SELECT json_array(id,created,reviewed,status,category_key) rev FROM targets ORDER BY id))`;
async function selection(db, category, qa) {
  if (!Object.hasOwn(categories, category)) return null;
  const r = await db
    .prepare(
      scopeRows +
        `SELECT count(*) n,count(rating) ratings,
    count(CASE WHEN status IN ('running','queued') THEN 1 END) active,${signature} revision FROM targets`,
    )
    .bind(...qa, category)
    .first();
  const token = await digest(category + "|" + r.revision);
  return {
    ...r,
    category,
    token,
    phrase: categories[category] + " " + r.n + "건 삭제",
  };
}
async function groupAction(db, b, qa, t) {
  if (typeof b.category !== "string" || !Object.hasOwn(categories, b.category))
    return invalid();
  const { revision, ...info } = await selection(db, b.category, qa);
  if (b.action === "preview") return response(info);
  if (
    b.action !== "trash" ||
    b.confirmed !== true ||
    b.token !== info.token ||
    b.phrase !== info.phrase ||
    b.count !== info.n ||
    !info.n ||
    info.active ||
    info.n > 500
  )
    return conflict();
  return archiveRecords(
    db,
    t,
    "run",
    "admin",
    scopeRows,
    `SELECT * FROM targets WHERE ${signature}=?`,
    [...qa, b.category, revision],
    info.n,
  );
}
async function removeRecord(db, b, visitor, t, qa) {
  if (
    b.confirmed !== true ||
    !validKey(b.id) ||
    !Number.isFinite(b.created) ||
    !["run", "feedback"].includes(b.kind) ||
    (b.reviewed !== null && !Number.isFinite(b.reviewed)) ||
    b.count !== 1 ||
    typeof b.category !== "string" ||
    !Object.hasOwn(categories, b.category)
  )
    return invalid();
  const args = [...qa, b.category, b.id, b.created, b.reviewed];
  let filter = "id=? AND created=? AND reviewed IS ?";
  if (visitor !== null) {
    filter += " AND visitor=?";
    args.push(visitor);
  }
  if (b.kind === "feedback") filter += " AND rating IS NOT NULL";
  return archiveRecords(
    db,
    t,
    b.kind,
    visitor === null ? "admin" : "self",
    scopeRows,
    "SELECT * FROM targets WHERE " + filter,
    args,
    1,
  );
}
// Every subsequent write targets only records captured by this specific batch.
async function archiveRecords(db, t, kind, actor, prefix, select, args, count) {
  const batch = id();
  const save = db
    .prepare(
      prefix +
        `INSERT INTO recovery(entry,batch_id,kind,job,visitor,category,actor,removed,payload,events,cache_result)
    SELECT lower(hex(randomblob(16))),?,?,j.id,j.visitor,j.category_key,?,?,${backupRow},
      (SELECT json_group_array(json_object('occurred',occurred,'event',event,'previous',previous)) FROM worker_events WHERE job=j.id),
      (SELECT result FROM jobs src WHERE j.engine='cache' AND src.visitor=j.visitor AND src.id=json_extract(j.result,'$.cachedFrom'))
    FROM (${select}) j RETURNING entry`,
    )
    .bind(...args.slice(0, 4), batch, kind, actor, t, ...args.slice(4));
  const keys = "SELECT job FROM recovery WHERE batch_id=?";
  const writes = [save];
  if (kind === "feedback") {
    writes.push(
      db
        .prepare(
          `UPDATE jobs SET rating=NULL,issue=0,comment=NULL,reviewed=NULL,
        category=CASE WHEN category IS NULL AND test_override IS NULL AND
          (SELECT category FROM recovery WHERE batch_id=? AND job=jobs.id)<>'real'
          THEN (SELECT category FROM recovery WHERE batch_id=? AND job=jobs.id) ELSE category END
        WHERE id IN (${keys})`,
        )
        .bind(batch, batch, batch),
    );
  } else {
    writes.push(
      db
        .prepare(
          `UPDATE jobs AS c SET result=json_set(
       json_remove((SELECT src.result FROM jobs src WHERE src.id=json_extract(c.result,'$.cachedFrom')),'$.timings','$.cachedFrom'),
       '$.cached',json('true'),'$.modelCalls',0,'$.cachedAt',json_extract(c.result,'$.cachedAt'))
       WHERE engine='cache' AND EXISTS (SELECT 1 FROM recovery r WHERE r.batch_id=? AND r.visitor=c.visitor
         AND r.job=json_extract(c.result,'$.cachedFrom'))`,
        )
        .bind(batch),
      db
        .prepare(`DELETE FROM worker_events WHERE job IN (${keys})`)
        .bind(batch),
      db
        .prepare(
          `INSERT INTO request_quota(visitor,expires,recovery_entry)
      SELECT j.visitor,j.created+60,r.entry FROM jobs j JOIN recovery r ON j.id=r.job
        WHERE r.batch_id=? AND j.created>?`,
        )
        .bind(batch, t - 60),
      db.prepare(`DELETE FROM jobs WHERE id IN (${keys})`).bind(batch),
    );
  }
  const written = (await db.batch(writes))[0].results.length;
  if (!written) return count === 1 ? missing() : conflict();
  return response({ ok: true, count: written, batch });
}
async function bin(db, visitor, url) {
  const offset = Math.max(
    0,
    Number.parseInt(url.searchParams.get("offset")) || 0,
  );
  const scope = url.searchParams.get("scope");
  let filters = "restored IS NULL",
    args = [];
  if (visitor !== null) {
    filters += " AND visitor=? AND actor='self'";
    args.push(visitor);
  }
  if (scope && Object.hasOwn(categories, scope)) {
    filters += " AND category=?";
    args.push(scope);
  }
  if (scope === "test") filters += " AND category<>'real'";
  const rows = (
    await db
      .prepare(
        `SELECT entry,kind,category,removed,actor,
     json_extract(payload,'$.question') question,json_extract(payload,'$.created') created,
     json_extract(payload,'$.rating') rating
   FROM recovery WHERE ${filters} ORDER BY removed DESC,entry LIMIT 11 OFFSET ?`,
      )
      .bind(...args, offset)
      .all()
  ).results;
  return response({ items: rows.slice(0, 10), more: rows.length > 10 });
}
async function restore(db, b, visitor, t) {
  if (!validKey(b.entry) || b.confirmed !== true) return invalid();
  const key = id();
  const mark = db
    .prepare(
      `UPDATE recovery SET restored=?,restore_key=? WHERE entry=? AND restored IS NULL
    AND (? IS NULL OR (visitor=? AND actor='self')) AND (
      (kind='run' AND NOT EXISTS (SELECT 1 FROM jobs WHERE id=recovery.job))
      OR (kind='feedback' AND EXISTS (SELECT 1 FROM jobs j WHERE j.id=recovery.job
          AND j.visitor=recovery.visitor AND j.created=json_extract(recovery.payload,'$.created')
          AND j.rating IS NULL AND j.reviewed IS NULL))) RETURNING entry`,
    )
    .bind(t, key, b.entry, visitor, visitor);
  const val = (k) => "json_extract(payload,'$." + k + "')";
  const active = "json_extract(payload,'$.status') IN ('running','queued')";
  const expr = (k) => {
    if (k === "lease") return "NULL";
    if (k === "finished")
      return "CASE WHEN " + active + " THEN restored ELSE " + val(k) + " END";
    if (k === "failure" || k === "status")
      return (
        "CASE WHEN " +
        active +
        " THEN '" +
        (k === "status" ? "failed" : "interrupted") +
        "' ELSE " +
        val(k) +
        " END"
      );
    if (k === "result")
      return `CASE WHEN cache_result IS NOT NULL AND NOT EXISTS
       (SELECT 1 FROM jobs src WHERE src.id=json_extract(json_extract(payload,'$.result'),'$.cachedFrom') AND src.visitor=recovery.visitor)
       THEN json_set(json_remove(cache_result,'$.timings','$.cachedFrom'),'$.cached',json('true'),'$.modelCalls',0,
       '$.cachedAt',json_extract(json_extract(payload,'$.result'),'$.cachedAt')) ELSE ${val(k)} END`;
    return val(k);
  };
  const query = (sql) => db.prepare(sql).bind(b.entry, key);
  const target = "entry=? AND restore_key=?";
  const r = await db.batch([
    mark,
    query(
      `INSERT INTO jobs(${fields.join(",")}) SELECT ${fields.map(expr).join(",")} FROM recovery WHERE ${target} AND kind='run'`,
    ),
    query(`INSERT INTO worker_events(occurred,event,job,previous)
      SELECT json_extract(e.value,'$.occurred'),json_extract(e.value,'$.event'),r.job,json_extract(e.value,'$.previous')
      FROM recovery r,json_each(r.events) e WHERE r.entry=? AND r.restore_key=? AND r.kind='run'`),
    query(`UPDATE jobs SET (rating,issue,comment,reviewed)=
      (SELECT ${["rating", "issue", "comment", "reviewed"].map(val).join(",")} FROM recovery WHERE entry=?)
      WHERE id IN (SELECT job FROM recovery WHERE restore_key=? AND kind='feedback')`),
    query(
      `DELETE FROM request_quota WHERE recovery_entry IN (SELECT entry FROM recovery WHERE ${target})`,
    ),
  ]);
  return r[0].results.length ? response({ ok: true }) : conflict();
}

// One V10 logical snapshot. Never include the snapshot in its own contents.
const baselineTables = {
  errors: "created code visitor source",
  heartbeat: "id seen boot since",
  jobs: "id visitor created question service period engine status claimed finished lease progress model calls result rating issue comment reviewed test_override category release attempts failure ack replay_of",
  request_quota: "visitor expires",
  visit_days: "visitor day first_seen",
  visits: "id seen",
  worker_events: "occurred event job previous",
};
const qualityTables = {
  errors: "created code visitor source",
  heartbeat: "id seen boot since",
  jobs: "id visitor created question service period engine status claimed finished lease progress model calls result rating issue comment reviewed test_override category release attempts failure ack replay_of",
  request_quota: "visitor expires recovery_entry",
  visit_days: "visitor day first_seen",
  visits: "id seen",
  worker_events: "occurred event job previous",
  recovery:
    "entry batch_id kind job visitor category actor removed payload events cache_result restored restore_key",
  pretrash_snapshot: "section part content captured",
};
async function captureBaseline(db, t) {
  if (await db.prepare("SELECT 1 FROM pretrash_snapshot LIMIT 1").first())
    return;
  await db.batch(
    Object.entries(baselineTables).map(([name, fields]) => {
      const pairs = fields
        .split(" ")
        .map((k) => "'" + k + "'," + k)
        .join(",");
      return db
        .prepare(
          `WITH RECURSIVE serialized(doc) AS MATERIALIZED
      (SELECT json_group_array(json_object(${pairs})) FROM ${name}),
      indices(n) AS (SELECT 0 UNION ALL SELECT n+1 FROM indices,serialized WHERE (n+1)*700<length(doc))
      INSERT OR IGNORE INTO pretrash_snapshot(section,part,content,captured)
      SELECT ?,n,substr(doc,n*700+1,700),? FROM indices,serialized
      WHERE NOT EXISTS (SELECT 1 FROM pretrash_snapshot WHERE section=?)`,
        )
        .bind(name, t, name);
    }),
  );
}
async function readBaseline(db, quality = false) {
  const { results } = await db
    .prepare(
      "SELECT section,part,content,captured FROM " +
        (quality ? "quality_snapshot" : "pretrash_snapshot") +
        " ORDER BY section,part",
    )
    .all();
  if (!results.length) return missing();
  const tables = {};
  for (const name of Object.keys(quality ? qualityTables : baselineTables)) {
    const parts = results.filter((r) => r.section === name);
    if (
      !parts.length ||
      parts.some((p, i) => p.part !== i || p.captured !== results[0].captured)
    )
      throw new Error("Snapshot incomplete");
    tables[name] = JSON.parse(parts.map((p) => p.content).join(""));
  }
  return response(
    { schema: quality ? "V13" : "V10", captured: results[0].captured, tables },
    200,
    {
      "Content-Disposition": quality
        ? 'attachment; filename="five-whys-baseline-v13.json"'
        : 'attachment; filename="five-whys-pretrash-v10.json"',
    },
  );
}

// The bundle contains private feedback. It cannot be read from the source archive
// or a preview without access to the immutable production snapshot.
async function qualityReport(db) {
  const part = await db
    .prepare(
      "SELECT content FROM quality_snapshot WHERE section='jobs' AND part=0",
    )
    .first();
  if (!part || typeof QUALITY_PACK === "undefined" || !QUALITY_PACK)
    return missing();
  const bytes = new TextEncoder().encode("fivewhys/eval/v16/" + part.content);
  const secret = await crypto.subtle.digest("SHA-256", bytes);
  const key = await crypto.subtle.importKey("raw", secret, "AES-GCM", false, [
    "decrypt",
  ]);
  const cipher = Uint8Array.from(atob(QUALITY_PACK), (c) => c.charCodeAt(0));
  const data = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: cipher.subarray(0, 12) },
    key,
    cipher.subarray(12),
  );
  return new Response(data, {
    headers: {
      "Cache-Control": "private, no-store",
      "Content-Type": "application/zip",
      "Content-Disposition": 'attachment; filename="Five-Whys-V13-V16.zip"',
      "X-Content-Type-Options": "nosniff",
    },
  });
}
const forms = recheckRoutes({
  response,
  missing,
  denied,
  invalid,
  conflict,
  id,
  audit: (q) => audit(q, "V16"),
  expire,
  wake,
  getRun,
  release: "V16",
  queueState,
});
async function route(req, env, url, ctx, trace) {
  const db = env.DB,
    t = now(),
    path = url.pathname.slice(5),
    post = req.method === "POST",
    headers = req.headers;
  if (!post && req.method !== "GET") return invalid();
  let b = {};
  if (post) {
    if (headers.get("Origin") && headers.get("Origin") !== url.origin)
      return denied();
    if (
      !headers.get("content-type")?.startsWith("application/json") ||
      Number(headers.get("content-length")) >
        (path.startsWith("worker/") ? 1500000 : 12000)
    )
      return invalid();
    try {
      b = await req.json();
    } catch {
      return invalid();
    }
    if (!b || typeof b !== "object") return invalid();
  }
  if (path === "recheck")
    return post ? forms.participant(env, ctx, b, t) : missing();
  if (path.startsWith("worker/")) {
    if (
      !post ||
      !env.WORKER_KEY ||
      headers.get("X-Worker-Key") !== env.WORKER_KEY
    )
      return denied();
    return bridge(db, path.slice(7), b, t);
  }
  if (
    path === "admin/field" ||
    path === "admin/recheck" ||
    path === "metrics" ||
    path === "admin/baseline" ||
    path === "admin/quality" ||
    path === "admin/delete" ||
    path === "admin/bin" ||
    path === "admin/restore" ||
    path === "admin/group" ||
    path === "admin/classify" ||
    path === "admin/export" ||
    path === "admin/replay" ||
    path === "admin/experiments" ||
    path === "admin/benchmark"
  ) {
    const owner =
      env.OWNER_EMAIL &&
      headers.get("oai-authenticated-user-id") &&
      headers.get("oai-authenticated-user-email")?.trim().toLowerCase() ===
        env.OWNER_EMAIL;
    if (!owner) return denied();
    if(path==="admin/field")return post?invalid():response(await fieldReport(db,url,t,flagSQL,qaScope(env)));
    if (path === "admin/recheck") return forms.admin(db, post, b, t);
    if (path === "admin/quality") return post ? invalid() : qualityReport(db);
    if (path === "admin/baseline")
      return readBaseline(db, url.searchParams.get("version") === "13");
    if (path === "admin/bin") return bin(db, null, url);
    if (path === "admin/restore")
      return post ? restore(db, b, null, t) : invalid();
    if (path === "admin/group")
      return post ? groupAction(db, b, qaScope(env), t) : invalid();
    if (path === "admin/delete")
      return post ? removeRecord(db, b, null, t, qaScope(env)) : invalid();
    if (path === "admin/experiments") {
      const compressed = Uint8Array.from(atob(EXPERIMENTS), (c) =>
        c.charCodeAt(0),
      );
      const stream = new Response(compressed).body.pipeThrough(
        new DecompressionStream("gzip"),
      );
      return new Response(stream, {
        headers: {
          "Content-Type": "application/json; charset=utf-8",
          "Content-Disposition": 'attachment; filename="five-whys-v9.json"',
          "Cache-Control": "private, no-store",
          "X-Content-Type-Options": "nosniff",
        },
      });
    }
    if (path === "admin/benchmark")
      return new Response("\uFEFF" + BENCHMARK, {
        headers: {
          "Content-Type": "text/csv; charset=utf-8",
          "Content-Disposition": 'attachment; filename="five-whys-v8.csv"',
          "Cache-Control": "private, no-store",
          "X-Content-Type-Options": "nosniff",
        },
      });
    if (path === "admin/classify") {
      if (!post || typeof b.id !== "string" || !/^[0-9a-f]{32}$/.test(b.id))
        return invalid();
      const category =
        "category" in b
          ? b.category
          : b.test === null
            ? null
            : b.test === true
              ? "dev"
              : b.test === false
                ? "real"
                : undefined;
      if (!["real", "ops", "dev", "load","auto","concurrent", null].includes(category))
        return invalid();
      const r = await db
        .prepare(
          "UPDATE jobs SET category=?, test_override=NULL WHERE id=? AND coalesce(category,'')<>'recheck' AND NOT (coalesce(release,'') IN ('V13','V16','V18','V19','V20') AND question GLOB '*(운영 점검 [A-H])')",
        )
        .bind(category, b.id)
        .run();
      return r.meta.changes ? response({ ok: true }) : missing();
    }
    if (path === "admin/replay") {
      if (!post || typeof b.id !== "string" || !/^[0-9a-f]{32}$/.test(b.id))
        return invalid();
      const source = await db
        .prepare(
          "SELECT question,service,period FROM jobs WHERE id=? AND coalesce(category,'')<>'recheck' AND status='failed'",
        )
        .bind(b.id)
        .first();
      if (!source) return missing();
      await expire(db, t);
      const key = id(),
        v = await digest("admin-replay:" + env.OWNER_EMAIL);
      const hold = audit(source.question).hold;
      const r = await db
        .prepare(
          `INSERT INTO jobs(id,visitor,created,question,service,period,engine,status,release,category,replay_of,finished,result,model)
       SELECT ?,?,?,?,?,?,?,?,?,'dev',?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM jobs WHERE status IN ('running','queued'))
       AND EXISTS(SELECT 1 FROM jobs WHERE id=? AND status='failed')
       AND NOT EXISTS(SELECT 1 FROM jobs WHERE replay_of=? AND created>?)`,
        )
        .bind(
          key,
          v,
          t,
          source.question,
          source.service,
          source.period,
          hold ? "scope" : "local",
          hold ? "held" : "queued",
          release,
          b.id,
          hold ? t : null,
          hold ? JSON.stringify(hold) : null,
          hold?.model || null,
          b.id,
          b.id,
          t - 60,
        )
        .run();
      if (!r.meta.changes) return response({ error: "busy" }, 429);
      await visit(db, v, t);
      if (!hold && env.RUNNER_URL)
        ctx.waitUntil(wake(env, key).catch(() => {}));
      return response({ id: key }, 202);
    }
    await expire(db, t);
    return metrics(
      db,
      url,
      t,
      [env.QA_RUN_ID || "", env.QA_VISITOR || "", env.QA_PERF_VISITOR || ""],
      !!env.RUNNER_URL,
    );
  }
  if (path === "examples")
    return response(
      ARCHIVE.map(({ id, question, status, title }) => ({
        id,
        question,
        status,
        title,
      })),
    );
  if (path.startsWith("examples/")) {
    const example = ARCHIVE.find((r) => r.id === path.slice(9));
    return example ? response(example) : missing();
  }
  let cookie = headers
    .get("cookie")
    ?.match(/(?:^|;\s*)__Host-fw=([0-9a-f]{64})(?:;|$)/)?.[1];
  const seed = cookie || id() + id(),
    visitor = await digest(seed);
  const session = cookie
    ? {}
    : {
        "Set-Cookie":
          "__Host-fw=" +
          seed +
          "; Max-Age=31536000; Path=/; Secure; HttpOnly; SameSite=Lax",
      };
  if(path==="study"){
    if(post&&!cookie)return invalid()
    const result=await studySession(db,visitor,t,b,post,headers)
    return result?response(result,200,session):invalid()
  }
  if(path==="availability"&&!post){
    const beat=await db.prepare("SELECT seen FROM heartbeat WHERE id=1").first()
    return response({release,db:true,workerRecent:!!beat&&beat.seen>t-100})
  }
  if (path === "bin") return cookie ? bin(db, visitor, url) : missing();
  if (path === "restore")
    return post && cookie ? restore(db, b, visitor, t) : missing();
  if (path === "delete") {
    if (!post) return invalid();
    return cookie ? removeRecord(db, b, visitor, t, qaScope(env)) : missing();
  }
  if (path === "session")
    return response({ alias: visitor.slice(0, 16), release }, 200, session);
  if (path === "health") {
    await captureBaseline(db, t);
    const beat = await db
      .prepare("SELECT seen FROM heartbeat WHERE id=1")
      .first();
    return response({
      local: beat?.seen > t - 100,
      auto: !!env.RUNNER_URL,
      model: env.QWEN_SIZE || "1.5",
    });
  }
  if (path === "config") {
    let bucket;
    if(!automation(headers)) {
      await visit(db,visitor,t)
      bucket=await fieldDay(db,visitor,t,null).catch(()=>{})
    }
    const health = await db
      .prepare("SELECT seen FROM heartbeat WHERE id=1")
      .first();
    return response(
      {
        cohort:bucket==="study"||bucket==="concurrent"?bucket:undefined,
        local: health?.seen > t - 100,
        auto: !!env.RUNNER_URL,
        model: env.QWEN_SIZE || "1.5",
      },
      200,
      session,
    );
  }
  if (path === "investigate" && post) {
    if (
      typeof b.question !== "string" ||
      !b.question.trim() ||
      b.question.length > 700 ||
      !services.includes(b.service) ||
      !periods.includes(b.period) ||
      !["auto", "local"].includes(b.engine)
    )
      return invalid();
    const group=requestClass(headers,b.question)
    trace.category=group||"real"
    trace.visitor=visitor
    if(!group && (await db.prepare("SELECT 1 joined FROM field_sessions WHERE visitor=? AND cohort='concurrent' AND until>? AND stopped IS NULL").bind(visitor,t).first()))trace.category="concurrent"
    await expire(db, t);
    const key =
      typeof b.requestId === "string" && /^[0-9a-f-]{36}$/.test(b.requestId)
        ? (await digest(visitor + ":" + b.requestId)).slice(0, 32)
        : id();
    const check = /\(운영 점검 [A-H]\)$/.test(b.question.trim());

    if (
      check &&
      (await db
        .prepare(
          "SELECT 1 FROM jobs WHERE status IN ('running','queued') LIMIT 1",
        )
        .first())
    )
      return response({ error: "busy" }, 409);
    const hold = audit(b.question).hold;
    const cached =
      !hold && cookie
        ? await previousAnswer(db, visitor, b, t, env.QWEN_SIZE || "0.5")
        : null;
    const immediate =
      hold ||
      (cached
        ? {
            cached: true,
            cachedFrom: cached.id,
            cachedAt: cached.finished,
            summary: cached.summary,
            modelCalls: 0,
          }
        : null);
    const q = await db
      .prepare(
        `INSERT OR IGNORE INTO jobs(id,visitor,created,question,service,period,engine,status,finished,model,result,release,category)
      SELECT ?,?,?,?,?,?,?,?,?,?,?,?,? WHERE (SELECT count(*) FROM jobs WHERE visitor=? AND created>?)
        + (SELECT count(*) FROM request_quota WHERE visitor=? AND expires>?) < 6
      AND (?=1 OR (SELECT count(*) FROM jobs WHERE status IN ('running','queued'))<12)
      AND (SELECT count(*) FROM jobs WHERE created>?) + (SELECT count(*) FROM request_quota WHERE expires>?) < 25
      AND (? IS NULL OR EXISTS(SELECT 1 FROM jobs WHERE id=? AND visitor=? AND engine='local' AND status='answered'))`,
      )
      .bind(
        key,
        visitor,
        t,
        b.question.trim(),
        b.service,
        b.period,
        hold ? "scope" : cached ? "cache" : "local",
        hold ? "held" : cached ? "answered" : "queued",
        immediate ? now() : null,
        hold?.model || cached?.model || null,
        immediate ? JSON.stringify(immediate) : null,
        release,
        trace.category==="real"?null:trace.category,
        visitor,
        t - 60,
        visitor,
        t,
        +!!immediate,
        t - 60,
        t,
        cached?.id ?? null,
        cached?.id ?? null,
        visitor,
      )
      .run();
    if (!q.meta.changes) {
      const old = await db
        .prepare(
          "SELECT question,service,period,release FROM jobs WHERE id=? AND visitor=?",
        )
        .bind(key, visitor)
        .first();
      if (old) {
        if (old.question !== b.question.trim() || old.service !== b.service || old.period !== b.period) return invalid();
        if (old.release===release && b.retried===true) await trackRetry(db,key);
        return response({ id: key, duplicate: true }, 200, session);
      }
      if (
        cached &&
        !(await db
          .prepare("SELECT id FROM jobs WHERE id=? AND visitor=?")
          .bind(cached.id, visitor)
          .first())
      )
        return response({ error: "Source changed" }, 409);
      await db
        .prepare("INSERT INTO errors(created,code,visitor,source) VALUES(?,429,?,?)")
        .bind(t, visitor, trace.category)
        .run();
      return backoff(db,visitor,t);
    }
    if(b.retried===true)await trackRetry(db,key);
    if (trace.category==="real" || trace.category==="concurrent"){
      await visit(db, visitor, t).catch(()=>{})
      await fieldDay(db,visitor,t,null).catch(()=>{})
    }
    if (hold) return response({ id: key, held: true }, 200, session);
    if (cached) return response({ id: key, cached: true }, 200, session);
    if (env.RUNNER_URL) ctx.waitUntil(wake(env, key).catch(() => {}));
    return response({ id: key }, 202, session);
  }
  if (path === "history") {
    await expire(db, t);
    const before = Number(url.searchParams.get("before")),
      cursor = url.searchParams.get("cursor");
    if (
      cursor &&
      (!/^[0-9a-f]{32}$/.test(cursor) ||
        !Number.isFinite(before) ||
        before <= 0)
    )
      return invalid();
    return response(
      (
        await db
          .prepare(
            `WITH flags AS (${flagSQL}) SELECT j.id,j.created,j.question,j.status,j.service,j.reviewed,f.category_key FROM jobs j JOIN flags f ON j.id=f.id WHERE j.visitor=? AND (? IS NULL OR (j.created,j.id)<(?,?)) ORDER BY j.created DESC,j.id DESC LIMIT 100`,
          )
          .bind(...qaScope(env), visitor, cursor, before, cursor)
          .all()
      ).results,
    );
  }
  const opened = /^run\/([a-f0-9]{32})\/opened$/.exec(path)
  if(opened && post && cookie){
    const own = await db.prepare("SELECT id FROM jobs WHERE id=? AND visitor=? AND release='V20' AND finished IS NOT NULL").bind(opened[1],visitor).first()
    if(!own)return missing()
    await db.prepare("INSERT INTO engagement_v20(job,opened) VALUES(?,?) ON CONFLICT(job) DO UPDATE SET opened=coalesce(engagement_v20.opened,excluded.opened)").bind(own.id,t).run()
    return response({ok:true})
  }
  const match = /^run\/([a-f0-9]{32})(\/feedback)?$/.exec(path);
  if (!match) return missing();
  if (match[2] && post) {
    if (
      !Number.isInteger(b.rating) ||
      b.rating < 1 ||
      b.rating > 5 ||
      typeof b.issue !== "boolean" ||
      typeof b.comment !== "string" ||
      b.comment.length > 1500
    )
      return invalid();
    const change = await db
      .prepare(
        "UPDATE jobs SET rating=?,issue=?,comment=?,reviewed=? WHERE id=? AND visitor=? AND finished IS NOT NULL",
      )
      .bind(b.rating, +b.issue, b.comment.trim(), t, match[1], visitor)
      .run();
    return change.meta.changes
      ? response({ ok: true, reviewed: t })
      : missing();
  }
  const row = await db
    .prepare(
      `WITH flags AS (${flagSQL}) SELECT j.*,f.category_key, src.result AS original FROM jobs j JOIN flags f ON j.id=f.id
      LEFT JOIN jobs src ON j.engine='cache' AND src.id=json_extract(j.result,'$.cachedFrom')
        AND src.visitor=j.visitor AND src.engine='local' AND src.status='answered'
      WHERE j.id=? AND j.visitor=?`,
    )
    .bind(...qaScope(env), match[1], visitor)
    .first();
  if (!row) return missing();
  if (!done.includes(row.status)) {
    if (
      (row.claimed
        ? row.claimed + (row.attempts >= 2 ? 240 : runLimit)
        : row.created + queueLimit) < t
    ) {
      await expire(db, t);
      const expired = await db
        .prepare("SELECT * FROM jobs WHERE id=? AND visitor=?")
        .bind(row.id, visitor)
        .first();
      return expired
        ? response(getRun({ ...expired, category_key: row.category_key }))
        : missing();
    }
    return response(
      {
        ...(await queueState(db, row, t)),
        status: row.status,
        question: row.question,
        steps: JSON.parse(row.progress || "[]"),
        engine: row.engine,
      },
      202,
    );
  }
  if (row.engine === "cache") {
    const ref = JSON.parse(row.result);
    if (!ref.cachedFrom) return response(getRun(row));
    if (!row.original) return missing();
    row.result = JSON.stringify({
      ...JSON.parse(row.original),
      ...ref,
      timings: null,
    });
  }
  return response(getRun(row));
}
export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    if (!url.pathname.startsWith("/api/")) return asset(url.pathname);
    const trace={};
    try {
      return await route(req, env, url, ctx,trace);
    } catch {
      if (url.pathname === "/api/investigate")
        try {
          await env.DB.prepare(
            "INSERT INTO errors(created,code,visitor,source) VALUES(?,500,?,?)",
          )
            .bind(
              now(),
              trace.visitor||await digest(
                req.headers
                  .get("cookie")
                  ?.match(/(?:^|;\s*)__Host-fw=([0-9a-f]{64})(?:;|$)/)?.[1] ||
                  id(),
              ),trace.category||"unclassified",
            )
            .run();
        } catch {}
      return response({ error: "Service unavailable" }, 500);
    }
  },
};
