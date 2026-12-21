import assert from "node:assert/strict";
import fs from "node:fs";
import { preflight } from "./preflight.mjs";
import { plan25, finish25 } from "./v25/insight.mjs";
import { logIndex25 } from "./v25/index25.mjs";
const load = (p) => JSON.parse(fs.readFileSync(p));
const plan = (q) => plan25(q, preflight(q));
const guards = load("guards.json");
for (const q of guards) {
  const p = plan(q);
  assert.equal(p.hold?.status, "held", q);
  assert.equal(p.hold.modelCalls, 0);
}
assert.equal(plan("주문 서비스 504 원인이 뭐야?").intent.simple, false);
assert.equal(plan("주문 오류 504가 뭐야?").intent.simple, true);
assert.equal(plan("주문 요청 ID 504의 경위").intent, undefined);
const raw = load("cases-v25-1.raw")[0];
const p = plan(
  "주문 장애 504 원인을 5 Whys로 분석하고 시간순 타임라인도 보여 줘. (개발자 테스트)",
);
const good = finish25(p, raw);
assert.equal(good.status, "answered");
assert.equal(good.points.filter((x) => /^\d\. 왜/.test(x.text)).length, 5);
assert.equal(good.sources.filter((s) => s.key.startsWith("doc:")).length, 0);
const times = good.points
  .filter((x) => /^\d\d:\d\d/.test(x.text))
  .map((x) => x.text.slice(0, 8));
assert.equal(times.length, 7);
assert.deepEqual(times, [...times].sort());
const logs = (r) => r.steps.find((s) => s.tool === "search_logs").data.output;
const change = (r) => r.sources.find((s) => s.key.startsWith("change:"));
const mutations = [
  (r) => (r.revision = "unknown"),
  (r) => (r.sources = []),
  (r) => (r.steps = r.steps.filter((t) => t.tool !== "search_logs")),
  (r) => (logs(r)[0].component = "different"),
  (r) => (logs(r)[0].ts = "2026-08-06T14:00:00+09:00"),
  (r) => logs(r).push({ ...logs(r)[0], message: "contradiction" }),
  (r) => (r.points[0].refs = [9999]),
  (r) => (change(r).raw = "foreign"),
  (r) => (r.reason = "conflict"),
];
for (const edit of mutations) {
  const copy = structuredClone(raw);
  edit(copy);
  const result = finish25(p, copy);
  assert.equal(result.status, "held", String(edit));
  assert.equal(result.sources.length, 0);
  assert.equal(result.points.length, 0);
}
let verified = 0;
for (const d of ["cases", "unseen", "probe"])
  for (const rep of [1, 2, 3]) {
    const tests = load(d + ".json");
    const jobs = load(d + "-v25-" + rep + ".raw");
    assert.equal(jobs.length, tests.length);
    for (const [n, [kind, q]] of tests.entries()) {
      const a = plan(q);
      assert.deepEqual(a, load(d + "-v25.plans")[n]);
      const out = a.hold || finish25(a, jobs[n]);
      if (out.status === "held") assert.equal(out.sources.length, 0);
      const trace = out.steps.find((t) => t.tool === "scenario_index");
      if (!trace) continue;
      for (const s of out.sources.filter((s) => s.key.startsWith("log:"))) {
        const r = s.record;
        assert.deepEqual(
          logIndex25.rows.find((x) => x[0] === r.id),
          [r.id, r.ts, r.service, r.level, r.component, s.raw],
        );
        verified++;
      }
    }
  }
console.log({ guards: guards.length, mutations: mutations.length, verified });
