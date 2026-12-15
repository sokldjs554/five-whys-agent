// Classify only after atomic INSERT has refused the request. No reservations.
export async function backoff(db, visitor, now) {
  const p = await db.prepare(`
    WITH limits AS (
      SELECT visitor,created+60 AS expires FROM jobs WHERE created>?
      UNION ALL SELECT visitor,expires FROM request_quota WHERE expires>?
    )
    SELECT count(*) as total, count(CASE WHEN visitor=? THEN 1 END) AS mine,
      min(expires) AS globalExpiry, min(CASE WHEN visitor=? THEN expires END) AS myExpiry,
      (SELECT count(*) FROM jobs WHERE status IN ('running','queued')) AS active,
      (SELECT avg(d) FROM (SELECT finished-claimed d FROM jobs
        WHERE status='answered' AND engine='local' AND finished>? AND claimed IS NOT NULL
        ORDER BY finished DESC LIMIT 20)) AS typical
    FROM limits`).bind(now-60,now,visitor,visitor,now-86400).first();
  const cause=p.mine>=6 ? 'visitor' : p.total>=25 ? 'rate' : p.active>=12 ? 'queue' : 'busy';
  const delay = Math.max(1,
    p.mine>=6 ? p.myExpiry-now : 0,
    p.total>=25 ? p.globalExpiry-now : 0,
    cause==='queue' ? Math.min(20,(p.typical||4)*1.5) : 0);
  const retryAfter=Math.min(60,Math.ceil(delay));
  return Response.json({error:'busy',cause,retryAfter},{status:429,
    headers:{'Cache-Control':'private, no-store','Retry-After':String(retryAfter)}});
}
