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
// Run from the release checkout only. Network disabled for every request.
let egress=0;
global.fetch=async()=>{egress++;throw new Error('network not permitted')};
const n=Number(process.argv[2]), saved=Number(process.argv[3]);
const jobs = Array.from({length:n}, (_,i)=>{
 const headers = {"Content-Type":"application/json","X-FW-Traffic":"automation","Cookie":"__Host-fw="+crypto.randomUUID().replaceAll("-","").repeat(2)};
 if (i<saved) return new Request("https://example.org/api/examples/v25-timeline",{headers});
 headers['Idempotency-Key']=crypto.randomUUID();
 return new Request('https://example.org/api/investigate',{headers, method:"POST",body:JSON.stringify({requestId:headers['Idempotency-Key'],question:"주문 장애 504 원인을 5 Whys로 분석하고 시간순 타임라인도 보여 줘.",engine:"local",period:"전체 기간",service:"전체 서비스",refresh:true})});
});
const waits=[];
const responses=await Promise.all(jobs.map(r=>worker.fetch(r,env,{waitUntil:p=>waits.push(p)})));
await Promise.all(waits)
const status={},causes={}
for (const [i,r] of responses.entries()) {
 status[r.status]=(status[r.status]||0)+1;
 const body=await r.json();
 if(i<saved) {assert.equal(r.status,200);assert.equal(body.sources.length,7)}
 else if(r.status===429) {
  assert.equal(r.headers.get("Retry-After"),String(body.retryAfter));causes[body.cause]=(causes[body.cause]||0)+1;
 }else {assert.equal(r.status,202);assert.equal(body.brief.length,3)}
}
assert.equal(egress,0);
const check=sql=>db.prepare(sql).get().n;
const stored=check("select count(*) n from jobs"), queued=check("select count(distinct id) n from jobs where category='auto' and status='queued'");
assert.equal(stored,queued);assert.equal(queued,Math.min(n-saved,12));
assert.equal(check("select count(*) n from errors"),(status[429]||0));
console.log(JSON.stringify({n,saved,status,causes,stored,queued,egress}));
