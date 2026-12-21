import net from "node:net";
function signal(job){
 return new Promise(resolve=>{
  const client=net.createConnection(process.env.SIGNAL);
  const done=()=>{client.destroy();resolve()};
  client.setTimeout(200,done);
  client.once("connect",()=>client.write("RPUSH work "+job+"\r\n"));
  client.once("data",done);
  client.once("error",done);
 });
}
// Loopback-only V16 adapter. Source and migration files are read from a separate clean V16 checkout.
import fs from "node:fs";
import http from "node:http";
import {DatabaseSync} from "node:sqlite";
import {pathToFileURL} from "node:url";
import {resolve} from "node:path";
import {setTimeout as sleep} from 'node:timers/promises';
const base=resolve(process.env.BASE||"../base"), count=Number(process.env.WORKERS);
let source=fs.readFileSync(base+"/worker/main.js","utf8").replace('"./quality.mjs"',JSON.stringify(pathToFileURL(base+"/worker/quality.mjs").href));
if(count>2)source=source.replace('b.slots === 2 ? 2 : 1',String(count));
if(process.env.CAP)source=source.replace("'queued'))<12","'queued'))<"+Number(process.env.CAP));
if(process.env.LEASE)source=source.replaceAll("t - 240","t - "+Number(process.env.LEASE));
const worker=(await import("data:text/javascript;base64,"+Buffer.from(source).toString("base64"))).default;
const ddl=fs.readdirSync(base+"/drizzle").filter(x=>x.endsWith(".sql")).sort().map(f=>fs.readFileSync(base+"/drizzle/"+f,"utf8"));
let db,seed,commits=new Map(),claims=new Map(),reack=0,lose=false;
function prepare(sql){
 const stmt=db.prepare(sql);let bind=[];
 return {bind(...args){bind=args;return this},first(){return stmt.get(...bind)},all(){return {results:stmt.all(...bind)}},run(){return {meta:stmt.run(...bind)}}}
}
const env={DB:{prepare,batch:items=>{db.exec('BEGIN');try{const r=items.map(q=>q.all());db.exec('COMMIT');return r}catch(e){db.exec('ROLLBACK');throw e}}},WORKER_KEY:"loopback",QWEN_SIZE:"0.5"};
const summary=()=>db.prepare("SELECT id,status,calls,engine,attempts,created,claimed,finished,failure FROM jobs ORDER BY created").all();
function reset(){
 db?.close();db=new DatabaseSync(":memory:");
 for(const sql of ddl)db.exec(sql);
 commits.clear();claims.clear();reack=0;lose=false;
}
reset();
http.createServer(async(req,res)=>{
 const ret=(data,status=200)=>{res.writeHead(status,{'content-type':'application/json'});res.end(JSON.stringify(data))};
 try{
 let body="";for await (const part of req)body+=part;
 let u=req.url;
 if(u==="/reset"){
   if(summary().some(j=>['queued','running'].includes(j.status)))return ret({},409);
   reset();return ret({});
 }
 if(u==="/seed"){
   seed=db.prepare("SELECT * FROM jobs WHERE status='answered' AND engine='local' AND calls=1 AND question LIKE '%504%' ORDER BY created LIMIT 1").get();
   return ret({ok:!!seed});
 }
 if(u==="/prime"){
   // Warm identical, verified history in independent profiles. Exclude the fixtures from timings and quota window.
   const stmt=db.prepare("INSERT INTO jobs("+Object.keys(seed).join(",")+") VALUES("+Object.keys(seed).map(()=>"?").join(",")+")");
   for(const cookie of JSON.parse(body)){
    const hash=Buffer.from(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(cookie))).toString("hex");
    const old=Date.now()/1000-95;
    stmt.run(...Object.values({...seed,id:crypto.randomUUID().replaceAll("-",""),visitor:hash,created:old,claimed:old,finished:old,ack:null}));
   }
   return ret({ok:true});
 }
 if(u==="/lose"){lose=true;return ret({ok:true})}
 if(u==="/rows")return ret({jobs:summary(),commits:Object.fromEntries(commits),claims:Object.fromEntries(claims),reack,errors:db.prepare("select code,count(*) n from errors group by code").all()});
 if(u.startsWith("/done/")){
  const s=db.prepare("select status from jobs where id=?"),id=u.slice(6);
  for(let i=0;i<18000;i++){
    const r=s.get(id);if(!r)return ret({},404);
    if(!['queued','running'].includes(r.status))break;
    await sleep(20);
  }
  u="/api/run/"+id;
 }
 const headers={"Content-Type":"application/json","X-Worker-Key":"loopback","Cookie":req.headers.cookie||""};
 const r=await worker.fetch(new Request("http://localhost"+u,{headers,method:req.method,body:body||undefined}),env,{waitUntil(){}});
 const out=await r.json();
 if(u.endsWith('/claim')&&out.job)claims.set(out.job.id,(claims.get(out.job.id)||0)+1);
 if(u.endsWith('/complete')&&r.ok){
  const {id}=JSON.parse(body);
  if(out.duplicate)reack++;
  else commits.set(id,(commits.get(id)||0)+1);
  if(lose){lose=false;return ret({},503)}
 }
 if(process.env.SIGNAL && u==="/api/investigate" && r.status===202 && out.id)await signal(out.id);
 ret(out,r.status);
 }catch(e){console.error(e.message);ret({error:e.message},500)}
}).listen(+process.env.PORT,"127.0.0.1",()=>console.log('db ready'));
