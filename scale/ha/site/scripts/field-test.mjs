import assert from "node:assert/strict";
import fs from "node:fs";
import { DatabaseSync } from "node:sqlite";
import worker from "../dist/server/index.js";
const db = new DatabaseSync(":memory:");
for (const f of fs
  .readdirSync("drizzle")
  .filter((f) => f.endsWith(".sql"))
  .sort())
  db.exec(fs.readFileSync("drizzle/" + f, "utf8"));
const prepare = (sql) => {
  let args = [];
  const stmt = db.prepare(sql);
  return {
    bind(...values) {
      args = values;
      return this;
    },
    first() {
      return stmt.get(...args);
    },
    all() {
      return { results: stmt.all(...args) };
    },
    run() {
      return { meta: stmt.run(...args) };
    },
  };
};
const env = {
  DB: {
    prepare,
    batch: (arr) => {
      db.exec("BEGIN");
      try {
        const result = arr.map((s) => s.all());
        db.exec("COMMIT");
        return result;
      } catch (e) {
        db.exec("ROLLBACK");
        throw e;
      }
    },
  },
  OWNER_EMAIL: "test@example.com",
  WORKER_KEY: "test",
};
async function call(path, body, headers = {}, status = 200) {
  const res = await worker.fetch(
    new Request("https://example.org/api/" + path, {
      headers: { "Content-Type": "application/json", ...headers },
      method: body ? "POST" : "GET",
      body: body ? JSON.stringify(body) : undefined,
    }),
    env,
  );
  assert.equal(res.status, status, path);
  return res;
}
const cookie = (await call("config")).headers.get("set-cookie").split(";")[0];
const owner = {
  "oai-authenticated-user-id": "one",
  "oai-authenticated-user-email": env.OWNER_EMAIL,
};
const enrollment = { action: "join", cohort: "study", consent: true };
const h = { cookie };
const read = async (cohort = "study") =>
  (await call("admin/field?days=7&cohort=" + cohort, null, owner)).json();
const submit = (question, headers = h, code = 200) =>
  call(
    "investigate",
    { question, engine: "local", service: "주문 서비스", period: "전체 기간" },
    headers,
    code,
  );
await call("admin/field", null, h, 401);
await call("study", enrollment, {}, 400);
await call("study", { ...enrollment, consent: false }, h, 400);
await call("study", enrollment, { ...h, "X-FW-Traffic": "automation" }, 400);
const consent = (await (await call("study", enrollment, h)).json()).row;
assert.equal(consent.code.length, 16);
assert.equal(
  (await (await call("study", enrollment, h)).json()).row.code,
  consent.code,
);
const b = {
  cookie: (await call("study")).headers.get("set-cookie").split(";")[0],
};
assert.equal((await (await call("study", null, b)).json()).row, null);
await call("study", { ...enrollment, cohort: "concurrent" }, b);
await call("worker/pulse", { boot: "proof" }, { "X-Worker-Key": "test" });
await submit("주문 장애 매출 손실이 얼마야?", b);
await submit("추천 모델 지연 원인은?", { ...b, "X-FW-Traffic": "automation" });
for (const q of [" (개발자 테스트)", " (부하 테스트)", " (운영 점검 A)"])
  await submit("추천 모델 지연 원인은?" + q);
const firstBody = {
  question: "주문 504 원인?",
  engine: "local",
  service: "주문 서비스",
  period: "전체 기간",
  requestId: crypto.randomUUID(),
};
const id = (await (await call("investigate", firstBody, h, 202)).json()).id;
await submit("주문 장애 매출 손실이 얼마야?");
await submit("추천 모델 지연 원인은?");
await submit("추천 모델 지연 원인은?", h, 429);
const now = Date.now() / 1000;
db.prepare(
  "update jobs set status='answered',calls=1,claimed=created+0.1,finished=created+2.2,rating=4,result=? where id=?",
).run('{"partial":true}', id);
await call("run/" + id + "/opened", {}, b, 404);
await call("run/" + id + "/opened", {}, h);
const openedAt = db
  .prepare("SELECT opened FROM engagement_v20 where job=?")
  .get(id).opened;
await call("run/" + id + "/opened", {}, h);
assert.equal(
  db.prepare("SELECT opened FROM engagement_v20 where job=?").get(id).opened,
  openedAt,
);
const a = await read();
assert.deepEqual(
  [a.measured, a.success, a.peakBrowsers, a.retries],
  [3, 3, 1, 0],
);
assert.deepEqual(
  [
    a.joined,
    a.dau,
    a.wau,
    a.fresh,
    a.n,
    a.held,
    a.partial,
    a.answered,
    a.peak,
    a.limited,
    a.calls,
    a.score,
    a.ratings,
    a.browsers,
  ],
  [1, 1, 1, 1, 3, 2, 1, 0, 1, 1, 1, 4, 1, 1],
);
assert.equal(a.people[0].code, consent.code);
assert.equal(
  a.hours.reduce((s, x) => s + x.n, 0),
  4,
);
assert.ok(a.p95 > 2.19 && a.p95 < 2.21);
assert.equal(
  a.p50,
  db
    .prepare(
      "select finished-created d from jobs where visitor=(select visitor from jobs where id=?) and category IS NULL order by d limit 1 offset 1",
    )
    .get(id).d,
);
assert.equal(a.p99, a.p95);
for (const x of ["ops", "dev", "load", "auto", "concurrent"])
  assert.equal((await read(x)).n, 1, x);
assert.equal((await read("direct")).n, 0);
assert.equal((await read("recheck")).n, 0);
const general = await (await call("metrics", null, owner)).json();
assert.equal(general.all.n, 3);
assert.equal(general.errors[0], 1);
await call("study", { action: "leave" }, h);
assert.equal((await read()).current, 0);
assert.equal((await read()).n, 3);
const repeat = await (
  await call("investigate", { ...firstBody, retried: true }, h)
).json();
assert.equal(repeat.duplicate, true);
assert.equal(repeat.id, id);
assert.equal((await read()).retries, 1);
assert.equal((await read()).n, 3);
assert.equal(
  db.prepare("SELECT opened FROM engagement_v20 where job=?").get(id).opened,
  openedAt,
);
db.exec(
  "insert into field_days select visitor,cohort,date(day,'-1 day'),seen-86400 from field_days where cohort='study'",
);
assert.equal((await read()).returningToday, 1);
assert.equal((await read()).fresh, 0);
console.log(
  "Field consent, cookie separation, paths, prior scores, independent HTTP errors, concurrency and percentiles passed",
);
