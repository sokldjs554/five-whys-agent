// Isolated synthetic investigations only. No session, participant or admin routes.
import {DatabaseSync} from 'node:sqlite';
import http from 'node:http';
import fs from 'node:fs';
import worker from '../site/worker/main.js';
const secret=process.env.FIVEWHYS_WORKER_KEY;
if(!secret)throw Error('missing lab key');
const db=new DatabaseSync(':memory:');
const dir=process.env.SCHEMA;
for(const path of fs.readdirSync(dir).filter(x=>x.endsWith('.sql')).sort())db.exec(fs.readFileSync(dir+'/'+path,'utf8'));
function prepare(sql){
 const stmt=db.prepare(sql);let args=[];
 return {bind(...v){args=v;return this},first:()=>stmt.get(...args),all:()=>({results:stmt.all(...args)}),run:()=>({meta:stmt.run(...args)})};
}
const env={WORKER_KEY:secret,QWEN_SIZE:'0.5',DB:{prepare,batch(arr){
 db.exec('BEGIN');
 try{const out=arr.map(s=>s.all());db.exec('COMMIT');return out}
 catch(error){db.exec('ROLLBACK');throw error}
}}};
http.createServer(async(req,res)=>{
 try{
  if(req.url==='/health'){db.prepare('SELECT 1').get();return res.end('ok')}
  if(req.headers['x-worker-key']!==secret || !/^\/api\/(investigate|worker\/(claim|progress|complete|pulse)|run\/[0-9a-f]{32})$/.test(req.url)){
    res.writeHead(403);return res.end();
  }
  let body='';for await(const chunk of req){body+=chunk;if(body.length>1500000){res.writeHead(413);return res.end()}}
  const response=await worker.fetch(new Request('http://localhost'+req.url,{method:req.method,
   headers:{'Content-Type':'application/json','X-Worker-Key':secret,'Cookie':'__Host-fw='+'c'.repeat(64)},body:body||undefined}),env,{waitUntil(){}});
  res.writeHead(response.status,{'Content-Type':'application/json'});res.end(await response.text());
 }catch(e){res.writeHead(500);res.end()}
}).listen(+process.env.PORT,process.env.BIND||'127.0.0.1');
