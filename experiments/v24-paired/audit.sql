-- Read-only cross-check for the private SQLite/D1 schema. Aggregate output only.
WITH revisions AS (
  SELECT slot, run, scores, revision, created,
         row_number() OVER (PARTITION BY slot ORDER BY revision DESC) AS rn
  FROM wave24_score
), paired AS (
  SELECT i.slot, i.original, i.run, i.baseline AS x,
         json_extract(s.scores,'$[0]') AS y,
         a.visitor, a.finished-a.created AS old_s, b.finished-b.created AS new_s,
         a.calls AS old_calls, b.calls AS new_calls,
         json_extract(a.result,'$.summary') IS NOT json_extract(b.result,'$.summary')
         OR json_extract(a.result,'$.points') IS NOT json_extract(b.result,'$.points') AS changed
  FROM wave24_invite i
  JOIN jobs a ON a.id=i.original
  JOIN jobs b ON b.id=i.run
  JOIN revisions s ON s.slot=i.slot AND s.run=i.run AND s.rn=1
  WHERE a.release='V21' AND b.release='V24' AND b.category='recheck'
    AND a.rating=i.baseline AND a.question=b.question AND a.service=b.service AND a.period=b.period
    AND a.status IN ('held','answered') AND b.status IN ('held','answered')
    AND a.reviewed<=i.confirmed AND i.confirmed<=b.created AND b.finished<=s.created
    AND json_array_length(s.scores)=5 AND NOT EXISTS (
      SELECT 1 FROM json_each(s.scores) WHERE type<>'integer' OR value NOT BETWEEN 1 AND 5
    )
)
SELECT (SELECT count(*) FROM wave24_invite) invites,
       (SELECT count(*) FROM wave24_score) saved_revisions,
       (SELECT sum(duplicates) FROM wave24_invite) duplicate_submissions,
       count(*) valid_pairs, count(DISTINCT original) originals, count(DISTINCT run) runs,
       count(DISTINCT visitor) original_browsers,
       sum(x) before_sum, sum(y) after_sum, sum(y>x) up, sum(y=x) unchanged, sum(y<x) down,
       sum(changed) summary_or_points_changed,
       round(avg(old_s),5) before_s, round(avg(new_s),5) after_s,
       sum(old_calls) before_calls, sum(new_calls) after_calls
FROM paired;
