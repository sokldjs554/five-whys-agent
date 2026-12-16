// V19 cohorts use consent intervals, never a guessed mapping to earlier participants.
export function automation(headers) {
  return (
    /CloudflareBrowserRenderingCrawler|HeadlessChrome|bot\b|spider|crawler|python-requests|python-httpx|curl\/|wget\/|locust|k6\//i.test(
      headers.get("user-agent") || "",
    ) || headers.get("X-FW-Traffic") === "automation"
  );
}
export function requestClass(headers, question) {
  const s = question.trim();
  if (/\(운영 점검 [A-H]\)$/.test(s)) return "ops";
  if (/\(개발자 테스트\)$|개발자\s*테스트|배포\s*점검/.test(s)) return "dev";
  if (/부하\s*테스트|^\[load\]/i.test(s)) return "load";
  return automation(headers) ? "auto" : null;
}
export async function fieldDay(db, v, t, kind) {
  const row = await db
    .prepare(
      "SELECT cohort FROM field_sessions WHERE visitor=? AND started<=? AND until>? AND stopped IS NULL",
    )
    .bind(v, t, t)
    .first();
  const cohort = kind || row?.cohort || "direct";
  await db
    .prepare(
      "INSERT OR IGNORE INTO field_days(visitor,cohort,day,seen) VALUES (?,?,date(?,'unixepoch','+9 hours'),?)",
    )
    .bind(v, cohort, t, t)
    .run();
  return cohort;
}
export async function studySession(db, v, t, body, post, headers) {
  const get = () =>
    db
      .prepare(
        "SELECT code,cohort,until FROM field_sessions WHERE visitor=? AND until>? AND stopped IS NULL",
      )
      .bind(v, t)
      .first();
  if (!post) return { row: (await get()) ?? null };
  if (body.action === "leave") {
    await db
      .prepare(
        "UPDATE field_sessions SET stopped=? WHERE visitor=? AND stopped IS NULL",
      )
      .bind(t, v)
      .run();
    return { row: null };
  }
  if (
    !["study", "concurrent"].includes(body.cohort) ||
    body.consent !== true ||
    body.action !== "join" ||
    automation(headers)
  )
    return null;
  const code = crypto
    .randomUUID()
    .replaceAll("-", "")
    .slice(0, 16)
    .toUpperCase();
  await db.batch([
    db
      .prepare(
        "UPDATE field_sessions SET stopped=until WHERE visitor=? AND until<=? AND stopped IS NULL",
      )
      .bind(v, t),
    db
      .prepare(
        "INSERT OR IGNORE INTO field_sessions(visitor,code,cohort,started,until) VALUES(?,?,?,?,?)",
      )
      .bind(v, code, body.cohort, t, t + 604800),
  ]);
  const row = await get();
  if (!row) return null;
  await fieldDay(db, v, t, row.cohort);
  return { row };
}
export async function fieldReport(db, url, t, flags, qa) {
  const requested = url.searchParams.get("cohort");
  const cohort = [
    "study",
    "concurrent",
    "direct",
    "ops",
    "load",
    "dev",
    "auto",
    "recheck",
  ].includes(requested)
    ? requested
    : "study";
  const days = [1, 7, 30].includes(+url.searchParams.get("days"))
    ? Number(url.searchParams.get("days"))
    : 7;
  const today = Math.floor((t + 32400) / 86400) * 86400 - 32400;
  const start = today - 86400 * (days - 1);
  const date = (x) => new Date((x + 32400) * 1000).toISOString().slice(0, 10);
  // Attribute from immutable submission times. Soft-deleted jobs disappear until restored.
  const query = `WITH flags AS (${flags}),
 attributed AS (
 SELECT j.id,j.visitor,j.created,j.claimed,j.finished,j.status,j.rating,j.issue,j.engine,j.calls,j.failure,j.release,j.attempts,e.opened,e.retried,
 CASE WHEN j.status='answered' AND COALESCE(json_extract(j.result,'$.partial'),0)=1 THEN 1 ELSE 0 END partial,
 CASE WHEN j.category='recheck' THEN 'recheck' WHEN f.category_key<>'real' THEN f.category_key
 ELSE coalesce(s.cohort,'direct') END bucket, s.code
 FROM jobs j LEFT JOIN engagement_v20 e ON e.job=j.id LEFT JOIN flags f ON j.id=f.id
 LEFT JOIN field_sessions s ON s.visitor=j.visitor AND j.created>=s.started AND j.created<coalesce(s.stopped,s.until) AND j.created<s.until
 WHERE j.created>=? AND (j.release IN ('V19','V20') OR j.category='recheck')),
 a AS (SELECT * FROM attributed WHERE bucket=?),
 err AS (SELECT e.created,e.code FROM errors e LEFT JOIN field_sessions s ON s.visitor=e.visitor
 AND e.created>=s.started AND e.created<coalesce(s.stopped,s.until) AND e.created<s.until
 WHERE e.created>=? AND e.source IS NOT NULL AND CASE WHEN e.source='real' THEN coalesce(s.cohort,'direct') ELSE e.source END=?)
 `;
  const q = (sql, ...args) =>
    db.prepare(query + sql).bind(...qa, start, cohort, start, cohort, ...args);
  const rows = await db.batch([
    q(
      `SELECT count(*) n,count(distinct visitor) browsers,total(status='answered' AND partial=0) answered,
 total(partial) partial,total(status='held') held,total(status='failed') failed,total(finished IS NOT NULL) done,
 total(calls) calls,total(created>=?) recentIn,total(finished>=? AND status IN ('answered','held')) recentOut,total(engine='cache') hits,total(engine in ('cache','local')) eligible,
 total(issue) reports,count(rating) ratings,avg(rating) score,
 (SELECT count(*) FROM err WHERE code=429) limited,(SELECT count(*) FROM err WHERE code>=500) http5,
 (SELECT max(rps) FROM (SELECT count(*) rps FROM (SELECT created FROM a UNION ALL SELECT created FROM err) GROUP BY CAST(created AS INTEGER))) maxRps,
 (SELECT max(tps) FROM (SELECT count(*) tps FROM a WHERE status IN ('answered','held') GROUP BY CAST(finished AS INTEGER))) maxTps
 FROM a`,
      t - 60,
      t - 60,
    ),
    q(`, times AS (SELECT finished-created duration,row_number() OVER(ORDER BY finished-created) pos,count(*) OVER() n FROM a WHERE finished IS NOT NULL)
 SELECT max(CASE WHEN pos=(50*n+99)/100 THEN duration END) p50,
 max(CASE WHEN pos=(95*n+99)/100 THEN duration END) p95,max(CASE WHEN pos=(99*n+99)/100 THEN duration END) p99 FROM times`),
    q(
      `, edges AS (SELECT claimed ts,1 delta FROM a WHERE claimed IS NOT NULL AND coalesce(finished,?)>claimed UNION ALL
 SELECT finished,-1 FROM a WHERE claimed IS NOT NULL AND finished>claimed)
 SELECT coalesce(max(v),0) peak FROM (SELECT sum(delta) OVER (ORDER BY ts,delta ROWS UNBOUNDED PRECEDING) v FROM edges)`,
      t,
    ),
    q(
      `SELECT strftime('%H',created,'unixepoch','+9 hours') label,count(*) n FROM (SELECT created FROM a UNION ALL SELECT created FROM err) GROUP BY label ORDER BY label`,
    ),
    q(
      `SELECT date(created,'unixepoch','+9 hours') label,count(*) n,avg(rating) score,count(rating) votes,total(issue) reports FROM a GROUP BY label ORDER BY label`,
    ),
    q(
      `SELECT coalesce(failure,'unknown') reason,count(*) n,max(finished) last FROM a WHERE status='failed' GROUP BY failure ORDER BY last DESC LIMIT 10`,
    ),
    db
      .prepare(
        `WITH people AS (SELECT visitor,min(day) first,max(day) last FROM field_days WHERE cohort=? GROUP BY visitor)
 SELECT total(last=?) dau,total(last>=?) wau,total(last=? AND first=?) fresh,total(last=? AND first<?) returningToday FROM people`,
      )
      .bind(
        cohort,
        date(today),
        date(today - 518400),
        date(today),
        date(today),
        date(today),
        date(today),
      ),
    db
      .prepare(
        `SELECT count(*) joined,total(until>? AND stopped IS NULL) current FROM field_sessions WHERE cohort=? AND started>=?`,
      )
      .bind(t, cohort, start),
    db
      .prepare(
        "SELECT min(minute) first,count(*) n FROM field_pulses WHERE minute>=? AND minute<?",
      )
      .bind(Math.floor(start / 60), Math.floor(t / 60)),
    db.prepare("SELECT seen,since FROM heartbeat WHERE id=1"),
    db
      .prepare(
        "SELECT occurred,event,previous FROM worker_events WHERE occurred>=? ORDER BY occurred DESC LIMIT 10",
      )
      .bind(start),
    q(
      `SELECT code,count(*) n,count(rating) votes,avg(rating) score FROM a WHERE code IS NOT NULL AND bucket IN ('study','concurrent') GROUP BY code ORDER BY max(created) DESC LIMIT 100`,
    ),
    db
      .prepare(
        `SELECT day,count(*) n FROM field_days WHERE cohort=? AND day>=? GROUP BY day ORDER BY day`,
      )
      .bind(cohort, date(start)),
  ]);
  const extra = await q(`SELECT count(*) measured,
 total(status in ('answered','held')) success,total(coalesce(retried,0) OR coalesce(attempts,0)>1) retries,
 total(finished IS NOT NULL AND finished<=?) mature,
 total(finished IS NOT NULL AND finished<=? AND (opened IS NULL OR opened>finished+600)) unseen,
 (SELECT max(n) FROM (SELECT count(distinct visitor) n FROM (
   SELECT visitor,created stamp FROM a WHERE release='V20' UNION ALL SELECT visitor,opened stamp FROM a WHERE opened IS NOT NULL
 ) GROUP BY CAST(stamp/60 AS INTEGER))) peakBrowsers
 FROM a WHERE release='V20'`,t-600,t-600).first()
  const first = (i) => rows[i].results[0];
  const minutes = first(8);
  return {
    cohort,
    days,
    start,
    t,
    ...extra,
    ...first(0),
    ...first(1),
    ...first(2),
    ...first(6),
    ...first(7),
    hours: rows[3].results,
    daily: rows[4].results,
    failures: rows[5].results,
    active: rows[12].results,
    heartbeat: first(9) || null,
    events: rows[10].results,
    people: rows[11].results,
    observed: minutes.n,
    minutes: minutes.first === null ? 0 : Math.floor(t / 60) - minutes.first,
  };
}
