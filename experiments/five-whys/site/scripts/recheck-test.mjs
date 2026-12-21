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
      body: JSON.stringify(body),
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
const admin = async (body, status = 200) =>
  (await call("admin/recheck", body, owner, status)).json();
const use = async (code, action = "open", props = {}, status = 200) =>
  (
    await call("recheck", { code, action, ...props }, { cookie }, status)
  ).json();
const before = (await admin()).slots;
assert.equal(before.length, 10);
assert.equal(new Set(before.map((r) => r.code)).size, 10);
assert.ok(before.every((x) => x.original === null));
const [a, b, c] = before.map((x) => x.code);
const key = (i) => String(i).padStart(32, "0");
for (let i = 1; i <= 11; i++) {
  db.prepare(
    "INSERT INTO jobs(id,visitor,created,question,service,period,engine,status,finished,result,release,rating,comment,category) VALUES (?,?,?,?,?,?,'local','held',?,?,?,?,?,?)",
  ).run(
    key(i),
    "same",
    i,
    i === 2 ? "주문 서비스 504 원인?" : "추천 모델 지연" + i,
    "주문 서비스",
    "전체 기간",
    i + 1,
    JSON.stringify({ summary: "HIDDEN" }),
    i === 11 ? "V13" : "V10",
    1,
    "PRIVATE" + i,
    i === 11 ? "ops" : null,
  );
}
const baseline = () =>
  db
    .prepare("select * from jobs where release in ('V10','V13') order by id")
    .all();
const saved = baseline();
await call("admin/recheck", undefined, {}, 401);
await call("admin/recheck", {}, {}, 401);
await use(a, "open", {}, 401);
await use(key(99), "open", {}, 401);
const link = (slot, i, version = 0, expected = 200) =>
  admin(
    { slot, original: key(i), version, action: "match", confirm: true },
    expected,
  );
await link(1, 11, 0, 409);
await link(1, 1);
await link(2, 1, 0, 409);
await link(2, 2);
const opened = await use(a, "open", { slot: 2, original: key(2) });
assert.equal(opened.question, "추천 모델 지연1");
assert.equal(opened.review, null);
assert.doesNotMatch(
  JSON.stringify(opened),
  /PRIVATE|HIDDEN|rating|visitor|original/,
);
const [first, second] = await Promise.all([use(a, "start"), use(a, "start")]);
assert.equal(first.answer.status, "held");
assert.deepEqual(first, second);
assert.equal(
  db.prepare("select count(*) n from jobs where category='recheck'").get().n,
  1,
);
await link(1, 3, 2, 409);
const answer = {
  revision: 0,
  scores: [5, 4, 3, 2, 1],
  comment: "opinion",
  request: key(888),
};
await use(a, "submit", { ...answer, scores: [5, 4, 0, 2, 1] }, 400);
assert.equal((await use(a, "submit", answer)).kind, "first");
assert.equal((await use(a, "submit", answer)).kind, "duplicate");
assert.equal(
  (await use(a, "submit", { ...answer, request: key(880), revision: 1 })).kind,
  "duplicate",
);
await use(a, "submit", { ...answer, comment: "changed" }, 409);
assert.equal(
  (
    await use(a, "submit", {
      ...answer,
      revision: 1,
      request: key(889),
      comment: "changed",
    })
  ).kind,
  "edit",
);
assert.equal((await use(a)).review.comment, "changed");
assert.doesNotMatch(JSON.stringify(await use(b)), /opinion|changed|PRIVATE/);
await use(b, "submit", answer, 409);
assert.ok((await use(b, "start")).progress);
const take = async () =>
  (
    await (
      await call("worker/claim", { slots: 2 }, { "X-Worker-Key": "test" })
    ).json()
  ).job;
const job = await take();
assert.ok(job.question.includes("504"));
await call("run/" + job.id, undefined, { cookie }, 404);
await call(
  "worker/complete",
  {
    id: job.id,
    lease: job.lease,
    result: { status: "failed", reason: "timeout" },
  },
  { "X-Worker-Key": "test" },
);
assert.equal((await use(b)).answer.status, "failed");
assert.ok((await use(b, "start")).progress);
assert.notEqual((await take()).id, job.id);
await link(3, 3);
await link(3, 4, 1);
await use(c, "open", {}, 401);
const latest = (await admin()).slots;
assert.equal(latest[0].duplicates, 2);
assert.equal(latest[0].history.length, 2);
assert.equal(latest[0].history[1].comment, "opinion");
await admin({
  action: "rotate",
  slot: 1,
  version: latest[0].version,
  confirm: true,
});
await use(a, "open", {}, 401);
const summary = async (path) => (await call(path, undefined, owner)).json();
assert.equal((await summary("metrics?scope=ops")).total, 1);
assert.equal((await summary("metrics")).total, 10);
assert.equal((await summary("metrics")).all.score, 1);
assert.deepEqual(baseline(), saved);
assert.equal(
  (await worker.fetch(new Request("https://example.org/recheck"), env)).status,
  200,
);
console.log(
  "10 unlinked, confirmed-only binding, deny old/cross links, blind review, CAS duplicates/edits, retry, original and ops integrity OK",
);
