// The host bundles this module with the V16 worker. No visitor cookie is used as proof of identity.
export function recheckRoutes({
  response,
  missing,
  denied,
  invalid,
  conflict,
  id,
  audit,
  expire,
  wake,
  getRun,
  release,
  queueState,
}) {
  const codeOK = (x) => typeof x === "string" && /^[a-f0-9]{32}$/.test(x);
  const oldWhere =
    "release='V10' AND rating BETWEEN 1 AND 5 AND status IN ('answered','held') AND coalesce(category,'real')='real' AND coalesce(test_override,0)=0";
  const admin = async (db, post, b, t) => {
    if (post) {
      if (
        !Number.isInteger(b.slot) ||
        !Number.isInteger(b.version) ||
        b.confirm !== true
      )
        return invalid();
      if (b.action === "rotate") {
        const u = await db
          .prepare(
            "UPDATE recheck_invite SET code=?,version=version+1 WHERE slot=? AND version=?",
          )
          .bind(id(), b.slot, b.version)
          .run();
        return u.meta.changes ? response({ ok: true }) : conflict();
      }
      if (b.action !== "match" || !(b.original === null || codeOK(b.original)))
        return invalid();
      // A change revokes the previous link. Once started, the match is immutable.
      const u = await db
        .prepare(
          `UPDATE recheck_invite SET
     code=CASE WHEN original IS NULL THEN code ELSE ? END, original=?,confirmed=?, version=version+1
     WHERE slot=? AND version=? AND run IS NULL AND original IS NOT ?
     AND (? IS NULL OR (EXISTS(SELECT 1 FROM jobs WHERE id=? AND ${oldWhere})
     AND NOT EXISTS(SELECT 1 FROM recheck_invite WHERE original=?)))`,
        )
        .bind(
          id(),
          b.original,
          b.original ? t : null,
          b.slot,
          b.version,
          b.original,
          b.original,
          b.original,
          b.original,
        )
        .run();
      return u.meta.changes ? response({ ok: true }) : conflict();
    }
    const [orig, slots, revisions] = await db.batch([
      db.prepare(
        `SELECT id,question,rating,comment,json_extract(result,'$.summary') summary,json_extract(result,'$.points') points,json_extract(result,'$.advice') advice FROM jobs WHERE ${oldWhere} ORDER BY created,id`,
      ),
      db.prepare(
        `SELECT i.*, j.status,json_extract(j.result,'$.summary') summary,json_extract(j.result,'$.points') points,json_extract(j.result,'$.advice') advice FROM recheck_invite i LEFT JOIN jobs j ON i.run=j.id ORDER BY slot`,
      ),
      db.prepare(
        "SELECT slot,revision,created,scores,comment FROM recheck_score ORDER BY slot,revision DESC",
      ),
    ]);
    return response({
      originals: orig.results,
      slots: slots.results.map((s) => ({
        ...s,
        history: revisions.results
          .filter((r) => r.slot === s.slot)
          .map((r) => ({ ...r, scores: JSON.parse(r.scores) })),
      })),
    });
  };
  async function participant(env, ctx, b, t) {
    const db = env.DB;
    if (!codeOK(b.code)) return denied();
    if (!["open", "start", "submit"].includes(b.action)) return invalid();
    const invite = await db
      .prepare(
        `SELECT i.*,o.question,o.period,o.service FROM recheck_invite i
    JOIN (SELECT id,question,service,period FROM jobs WHERE ${oldWhere}) o ON o.id=i.original
    WHERE i.code=? AND i.confirmed IS NOT NULL`,
      )
      .bind(b.code)
      .first();
    if (!invite) return denied();
    await expire(db, t);
    const { slot, question, service, period, run, launches, version } = invite;
    const find = async () =>
      db
        .prepare(
          "SELECT j.* FROM jobs j JOIN recheck_invite i ON i.run=j.id WHERE i.slot=? AND i.code=? AND j.category='recheck'",
        )
        .bind(slot, b.code)
        .first();
    let job = await find();
    if (b.action === "start" && (!run || job?.status === "failed")) {
      if (launches >= 3) return response({ error: "attempts" }, 429);
      const key = id(),
        hold = audit(question).hold;
      // Compare and swap on the invite and insert the job in one D1 transaction.
      await db.batch([
        db
          .prepare(
            `UPDATE recheck_invite SET run=?,launches=launches+1,version=version+1 WHERE code=? AND version=? AND slot=? AND original=?
      AND (run IS NULL OR EXISTS(SELECT 1 FROM jobs WHERE id=run AND status='failed'))
      AND EXISTS(SELECT 1 FROM jobs WHERE id=original AND ${oldWhere})
      AND (SELECT count(*) FROM jobs WHERE status IN ('queued','running'))<12`,
          )
          .bind(key, b.code, version, slot, invite.original),
        db
          .prepare(
            `INSERT INTO jobs(id,visitor,created,question,service,period,engine,status,finished,result,model,category,release)
     SELECT ?,?,?,?,?,?,?,?,?,?,?,'recheck',? FROM recheck_invite WHERE slot=? AND run=?`,
          )
          .bind(
            key,
            "recheck-" + id(),
            t,
            question,
            service,
            period,
            hold ? "scope" : "local",
            hold ? "held" : "queued",
            hold ? t : null,
            hold ? JSON.stringify(hold) : null,
            hold?.model || null,
            release,
            slot,
            key,
          ),
      ]);
      job = await find();
      if (!job || job.status === "failed")
        return response({ error: "busy" }, 429);
      if (job.id === key && !hold && env.RUNNER_URL)
        ctx.waitUntil(wake(env, key).catch(() => {}));
    }
    const latest = () =>
      db
        .prepare(
          "SELECT revision,scores,comment,created FROM recheck_score WHERE slot=? ORDER BY revision DESC LIMIT 1",
        )
        .bind(slot)
        .first();
    if (b.action === "submit") {
      if (!job || !["answered", "held"].includes(job.status)) return conflict();
      if (
        !Number.isInteger(b.revision) ||
        b.revision < 0 ||
        !codeOK(b.request) ||
        !Array.isArray(b.scores) ||
        b.scores.length !== 5 ||
        !b.scores.every((n) => Number.isInteger(n) && n >= 1 && n <= 5) ||
        typeof b.comment !== "string" ||
        b.comment.length > 1500
      )
        return invalid();
      const scores = JSON.stringify(b.scores),
        comment = b.comment.trim();
      const u = await db
        .prepare(
          `INSERT OR IGNORE INTO recheck_score(slot,revision,request,created,scores,comment,run)
    SELECT slot,?,?,?,?,?,run FROM recheck_invite WHERE slot=? AND code=? AND run=?
    AND ?=coalesce((SELECT max(revision) FROM recheck_score WHERE slot=?),0)
    AND NOT EXISTS(SELECT 1 FROM recheck_score WHERE slot=? AND revision=? AND scores=? AND comment=?)`,
        )
        .bind(
          b.revision + 1,
          b.request,
          t,
          scores,
          comment,
          slot,
          b.code,
          job.id,
          b.revision,
          slot,
          slot,
          b.revision,
          scores,
          comment,
        )
        .run();
      if (!u.meta.changes) {
        const prev = await latest();
        if (!prev || prev.scores !== scores || prev.comment !== comment)
          return conflict();
        await db
          .prepare(
            "UPDATE recheck_invite SET duplicates=duplicates+1 WHERE slot=? AND code=?",
          )
          .bind(slot, b.code)
          .run();
        return response({ kind: "duplicate", revision: prev.revision });
      }
      return response({
        kind: b.revision ? "edit" : "first",
        revision: b.revision + 1,
      });
    }
    const last = await latest();
    const state = {
      question,
      service,
      period,
      launches: job && job.id !== run ? launches + 1 : launches,
      review: last ? { ...last, scores: JSON.parse(last.scores) } : null,
    };
    if (job) {
      if (["queued", "running"].includes(job.status))
        state.progress = {
          status: job.status,
          ...(await queueState(db, job, t)),
          steps: JSON.parse(job.progress || "[]").map((s) => s.title),
        };
      else {
        const r = getRun(job);
        // Only this invitation's fresh result. Never return previous reviews, run IDs or worker metadata.
        state.answer = Object.fromEntries(
          [
            "status",
            "question",
            "service",
            "period",
            "duration",
            "created",
            "summary",
            "advice",
            "model",
            "modelCalls",
            "release",
            "points",
            "sources",
            "partial",
            "failure",
            "steps",
          ].map((k) => [k, r[k]]),
        );
      }
    }
    return response(state);
  }
  return { admin, participant };
}
