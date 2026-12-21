// Isolated integration. Use the real V17 routes and V16 Python consumer with synthetic records.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {once} from "node:events";
import {createServer} from "node:http";
import {DatabaseSync} from "node:sqlite";
import {readFileSync,readdirSync} from "node:fs";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
const root=resolve(process.env.BASE||"base");
const url=p=>JSON.stringify(pathToFileURL(resolve(p)).href);
const src=readFileSync("site/worker/main.js","utf8")
 .replace('"./quality.mjs"',url(root+"/worker/quality.mjs"))
 .replace('"./recheck.mjs"',url('site/worker/recheck.mjs'));
const api=(await import('data:text/javascript;base64,'+Buffer.from(src).toString('base64'))).default;
const db=new DatabaseSync(':memory:');
for(const f of readdirSync(root+'/drizzle').filter(n=>n.endsWith('.sql')).sort())
 db.exec(readFileSync(root+'/drizzle/'+f,'utf8'));
const id='a'.repeat(32);
db.prepare("INSERT INTO jobs(id,visitor,created,question,service,period,engine,status,finished,rating,comment,result,release) VALUES(?,?,1,?,?,?,'local','held',2,1,'HIDDEN','{}','V10')")
 .run(id,"synthetic","주문 504 원인?","주문 서비스","전체 기간");
db.exec(readFileSync('site/drizzle/0007_recheck.sql','utf8'));
function prepare(sql){
 const stmt=db.prepare(sql);let a=[];
 return {bind(...v){a=v;return this},first(){return stmt.get(...a)},all(){return {results:stmt.all(...a)}},run(){return {meta:stmt.run(...a)}}}
}
const env={OWNER_EMAIL:'owner@example.org',WORKER_KEY:'local',QWEN_SIZE:'0.5',DB:{prepare,batch(items){
 db.exec("BEGIN");
 try{const rows=items.map(i=>i.all());db.exec("COMMIT");return rows}
 catch(e){db.exec("ROLLBACK");throw e}
}}};
const http=createServer(async(req,res)=>{
 let body='';for await(const s of req)body+=s;
 const response=await api.fetch(new Request('http://127.0.0.1'+req.url,{method:'POST',body,headers:req.headers}),env);
 res.writeHead(response.status);res.end(await response.text());
});
http.listen(0,'127.0.0.1');await once(http,'listening');
try {
 const owner={'oai-authenticated-user-id':'one','oai-authenticated-user-email':env.OWNER_EMAIL};
 const call=async(path,body,headers={})=>{
  const r=await api.fetch(new Request('http://localhost/api/'+path,{method:body?'POST':'GET',body:JSON.stringify(body),headers:{'Content-Type':'application/json',...headers}}),env);
  assert.equal(r.status,200);return r.json()
 };
 const admin=b=>call('admin/recheck',b,owner);
 const {code}=(await admin()).slots[0];
 await admin({slot:1,original:id,version:0,action:'match',confirm:true});
 const use=(action,data)=>call('recheck',{code,action,...data});
 assert.ok((await use('start')).progress);
 assert.ok((await use('start')).progress);
 const py=spawn(process.env.RUNPY||resolve("runner-env/bin/python"),["-c",`
from backend import hosted as h
h.BASE="http://127.0.0.1:${http.address().port}/api/worker/"
try:
 job=h.take("integration")
 assert job and job["question"]
 h.process(job)
 assert h.take("check") is None
finally:h.shutdown()
`],{cwd:root+'/runner',env:{...process.env,NO_PROXY:'*',PYTHONDONTWRITEBYTECODE:'1',PYTHONPATH:root+'/runner/vendor/fivewhys-agent/src',QWEN_SIZE:'0.5',LOCAL_QWEN_PORT:'19795',FIVEWHYS_WORKER_KEY:'local',FIVEWHYS_LOCAL_ENABLED:'1'},stdio:'inherit',timeout:100000});
 assert.equal((await once(py,'exit'))[0],0);
 const data=await use('open');
 assert.equal(data.answer.status,'answered');
 assert.equal(data.answer.modelCalls,1);
 assert.ok(data.answer.sources.some(s=>s.key==='change:2'));
 assert.doesNotMatch(JSON.stringify(data),/HIDDEN|rating|visitor|original/);
 const form={revision:0,request:'f'.repeat(32),scores:[4,4,3,3,5],comment:'simulation'};
 assert.equal((await use('submit',form)).kind,'first');
 assert.equal((await use('submit',form)).kind,'duplicate');
 assert.equal((await admin()).slots[0].history.length,1);
 assert.equal(db.prepare("select count(*) n from jobs where category='recheck'").get().n,1);
 assert.deepEqual(db.prepare('select * from before17_jobs').all(),db.prepare("select * from jobs where release='V10'").all());
 console.log(JSON.stringify({suite:'isolated recheck with real model',status:data.answer.status,model:data.answer.model,calls:data.answer.modelCalls,citations:data.answer.sources.map(s=>s.key),starts:2,jobs:1,submits:2,revisions:1,originalUnchanged:true}));
} finally {http.close()}
