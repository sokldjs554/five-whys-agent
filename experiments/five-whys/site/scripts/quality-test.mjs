import assert from "node:assert/strict";
import { assess, reconcile } from "../worker/quality.mjs";
const ops = assess("주문 중계기가 회신을 못 받아요 (운영 점검 F)");
assert.equal(ops.symptom, "gateway");
for (const q of [
  "추천 엔진의 504 로그",
  "채팅 API 응답 지연",
  "수집 서비스 504",
  "결제 처리 중 HikariPool 지연",
  "이번 주문 API 장애",
  "2026-11-07 주문 504",
  "주문 502 혹은 504",
  "모델이 200을 반환하고 지연",
  "주문 API에서 504가 아니었음",
])
  assert.ok(assess(q).hold, q);
const log = {
  id: 3,
  service: "api-gateway",
  message: "upstream timeout order-service 504",
  level: "ERROR",
  ts: "2026-07-03T14:07:21+09:00",
};
const change = {
  id: 2,
  service: "order-service",
  kind: "deploy",
  description: "v2.4.0 customer_ref",
  ts: "2026-07-03T13:20:00+09:00",
};
function sample(l = log, c = change) {
  return {
    status: "answered",
    reason: "verified",
    points: [{ refs: [1, 2] }],
    sources: [
      { key: "change:2", record: c, raw: c.description, date: c.ts },
      { key: "log:3", record: l, raw: l.message, date: l.ts },
    ],
    steps: [
      { tool: "list_change_events", data: { status: "ok", output: [c] } },
      { tool: "search_logs", data: { status: "ok", output: [l] } },
    ],
  };
}
assert.equal(reconcile(ops, sample()).status, "answered");
const conflict = sample();
conflict.steps[1].data.output.push({ ...log, message: "different" });
const stale = sample();
stale.sources[0].raw = "unverified";
const forged = sample();
forged.points[0].refs = [12];
for (const r of [
  sample({ ...log, service: "shipping" }),
  sample({ ...log, ts: "2024-07-03T14:01:00+09:00" }),
  sample({ ...log, message: "200 OK" }),
  sample(log, { ...change, service: "user-service" }),
  conflict,
  stale,
  forged,
]) {
  const checked = reconcile(ops, r);
  assert.equal(checked.status, "held");
  assert.equal(checked.sources.length, 0);
}
assert.equal(reconcile(assess("14시 10분 주문 504"), sample()).status, "held");
assert.equal(
  reconcile(assess("주문 504 원인, 그때의 매출과 손실액"), sample()).partial,
  true,
);
console.log(
  "Cross-domain, time, conflicts, provenance, malformed refs and partial answers passed",
);
