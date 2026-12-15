import fs from "node:fs";
import http from "node:http";
import { DatabaseSync } from "node:sqlite";
import { pathToFileURL } from "node:url";
const level=Number(process.env.EXPERIMENT);
const main=pathToFileURL(process.cwd()+"/worker/main.js");
async function application(){
  if(level===5)return import('../site/worker/main.js');
  if(level<2) return import(main);
  const ref=new URL('./quality.mjs',main).href;
  const policy=new URL('./policy.mjs',import.meta.url).href;
  const js=fs.readFileSync(main,'utf8');
  const marker='import { assess, reconcile } from "./quality.mjs";';
  if(!js.includes(marker)) throw Error('Unexpected V16 adapter');
  const adapted=js.replace(marker,`import {assess as baseAssess,reconcile} from "${ref}";
    import {decide} from "${policy}";
    const assess=(q,security)=>decide(baseAssess,q,security,${level>=2});`);
  return import('data:text/javascript;base64,'+Buffer.from(adapted).toString('base64'));
}
const worker=(await application()).default;
let db;
function init() {
  db?.close();
  db = new DatabaseSync(":memory:");
  for (const f of fs
    .readdirSync("drizzle")
    .filter((f) => f.endsWith(".sql"))
    .sort())
    db.exec(fs.readFileSync("drizzle/" + f, "utf8"));
}
function prepare(sql) {
  const s = db.prepare(sql);
  let v = [];
  return {
    bind(...a) {
      v = a;
      return this;
    },
    first() {
      return s.get(...v);
    },
    run() {
      return { meta: s.run(...v) };
    },
    all() {
      return { results: s.all(...v) };
    },
  };
}
const env = {
  DB: { prepare, batch: (a) => a.map((s) => s.all()) },
  WORKER_KEY: "bench-only",
  QWEN_SIZE: "0.5",
};
init();
import readline from "node:readline";
const api=async(path,b)=>{
 const r=await worker.fetch(new Request('https://localhost/api/'+path,{headers:{Cookie:'__Host-fw='+'b'.repeat(64),'X-Worker-Key':'bench-only','Content-Type':'application/json'},method:b?'POST':'GET',body:b?JSON.stringify(b):undefined}),env,{waitUntil(){}});
 if(!r.ok) throw Error(path+' '+r.status+' '+await r.text());
 return r.json()
}
for await(const line of readline.createInterface({input:process.stdin})){
 const x=JSON.parse(line);let reply;
 if(x.init){init();reply={ready:true}}
 else if(x.question){let req=await api('investigate',{...x,engine:'local',service:'주문 서비스',period:'전체 기간'});
 if(req.cached||req.held) reply={out:await api('run/'+req.id)};
 else reply=await api('worker/claim',{boot:'test'})}
 else {await api('worker/complete',x);reply={out:await api('run/'+x.id)}}
 console.log(JSON.stringify(reply))
}
