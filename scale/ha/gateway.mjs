// A private, finite synthetic corpus. No participant routes or arbitrary user input.
import {createClient} from 'redis'
import {createServer} from 'node:http'
import {assess,reconcile} from '../../experiments/five-whys/submission/site/worker/quality.mjs'
import {decide} from '../../experiments/five-whys/submission/site/worker/policy.mjs'
import {setTimeout as wait} from 'node:timers/promises'
const env=process.env, secret=env.LAB_KEY
if (!secret) throw Error('Missing ephemeral key')
import Redis from 'ioredis'
const cluster=env.REDIS_SENTINELS
const redis=new Redis({
 ...(cluster?{sentinels:cluster.split(',').map(a=>({host:a.split(':')[0],port:Number(a.split(':')[1]||26379)})),name:'fw',sentinelPassword:secret,role:'master',sentinelRetryStrategy:()=>300}:{host:env.REDIS_HOST||'127.0.0.1',port:+env.REDIS_PORT||6379}),
 password:secret,lazyConnect:true,maxRetriesPerRequest:1,connectTimeout:1200,commandTimeout:3500,socketTimeout:5000,
 reconnectOnError:e=>e.message.includes('READONLY'),retryStrategy:()=>200})
redis.on('error',e=>console.error('broker',e.code||'reconnect'))
// Sentinel election can outlast initial TCP connection. Keep readiness off until a master is available.
await redis.connect().catch(()=>{})
for(let i=0;redis.status!=='ready' && i<160;i++)await wait(500)
if(redis.status!=='ready')throw Error('primary unavailable')
const r={xGroupCreate:(key,group,id)=>redis.xgroup('CREATE',key,group,id,'MKSTREAM'),
 xLen:k=>redis.xlen(k),hGet:(k,f)=>redis.hget(k,f),hGetAll:k=>redis.hgetall(k),
 eval:(script,args)=>redis.eval(script,0,...args.arguments),get isReady(){return redis.status==='ready'}}
try{await r.xGroupCreate('in','agents','0',{MKSTREAM:true})}catch(e){if(!e.message.includes('BUSYGROUP'))throw e}
const questions=['주문 504 원인?','커넥션 풀 고갈과 캐시 스탬피드 차이?','추천 모델 지연 원인은?','주문 서비스 장애의 매출 손실이 얼마야?']
const plans=questions.map(q=>decide(assess,q,null,true))
const admit=`
local key='j:'..ARGV[1]
local prior=redis.call('HGET',key,'identity')
if prior then
 if prior~=ARGV[2] then return {-1,0} end
 return {2,0}
end
local now=tonumber(ARGV[5])
local cap=tonumber(ARGV[6])
local rate=tonumber(ARGV[7])
local user='user:'..ARGV[3]
local function blocked(k,n)
 redis.call('ZREMRANGEBYSCORE',k,'-inf',now-60000)
 return redis.call('ZCARD',k)>=n
end
if blocked('rate',rate) or blocked(user,6) then return {0,60} end
local value=ARGV[8]
local cached=0
if ARGV[9]=='1' and value=='' then
 value=redis.call('GET','cache:v18:'..ARGV[2]) or ''
 if value~='' then cached=1 end
end
local active=redis.call('XLEN','in')
if value=='' and active>=cap then return {0,2} end
for _,k in ipairs({'rate',user}) do
 redis.call('ZADD',k,now,ARGV[1])
 redis.call('EXPIRE',k,61)
end
-- A legacy worker may have recreated an expired hash without an identity.
-- Clear that incomplete generation only after admission has been accepted.
redis.call('DEL',key)
redis.call('HSET',key,'identity',ARGV[2],'created',now,'cached',cached,'kind',ARGV[4])
if value~='' then
 redis.call('HSET',key,'value',value,'finished',now,'commits',1)
else
 local mid=redis.call('XADD','in','*','job',ARGV[1],'q',ARGV[10],'kind',ARGV[4],'created',ARGV[5])
 redis.call('HSET',key,'mid',mid)
end
redis.call('EXPIRE',key,7200)
return {1,active,cached}
`
// Fence both the admission's message ID and the current worker's ownership.
const commit=`
local j='j:'..ARGV[1]
if redis.call('EXISTS',j)==0 or redis.call('HEXISTS',j,'identity')==0 then return -2 end
if redis.call('HGET',j,'mid')~=ARGV[2] or redis.call('HGET',j,'owner')~=ARGV[3] then return -1 end
local m=redis.call('XPENDING','in','agents',ARGV[2],ARGV[2],1)
if #m==0 then return 0 end
if m[1][2]~=ARGV[3] or redis.call('HEXISTS',j,'value')==1 then return -1 end
local entry=redis.call('XRANGE','in',ARGV[2],ARGV[2])
if #entry==0 then return -1 end
local fields=entry[1][2]
local job=nil
for i=1,#fields,2 do
 if fields[i]=='job' then job=fields[i+1] end
end
if job~=ARGV[1] then return -1 end
redis.call('HSET',j,'value',ARGV[4],'finished',ARGV[5],'worker',ARGV[3],'commits',1)
if ARGV[6]=='cache' then
 redis.call('SET','cache:v18:'..redis.call('HGET',j,'identity'),ARGV[4],'EX',900)
end
if ARGV[6]=='dead' then redis.call('XADD','dead','*','job',ARGV[1],'error',ARGV[7]) end
redis.call('XACK','in','agents',ARGV[2])
redis.call('XDEL','in',ARGV[2])
return 1
`
const evaluate=(script,...args)=>r.eval(script,{arguments:args.map(String)})
createServer(async(req,res)=>{
 const reply=(code,x)=>{res.writeHead(code,{'Content-Type':'application/json'});res.end(JSON.stringify(x))}
 try{
  if(req.url==='/live')return reply(200,{up:true})
  if(req.url==='/ready')return reply(r.isReady?200:503,{ready:r.isReady})
  if(req.headers['x-lab']!==secret)return reply(403,{})
  if(req.url==='/stats')return reply(200,{active:await r.xLen('in'),dead:await r.xLen('dead')})
  let raw=''
  for await(const x of req){raw+=x;if(raw.length>500000)return reply(413,{})}
  const b=JSON.parse(raw||'{}')
  if(!/^[a-f0-9]{32}$/.test(b.id))return reply(400,{})
  if(req.url==='/submit'){
   if(!Number.isInteger(b.q)||!plans[b.q]||!/^\w{1,60}$/.test(b.client)||!['model','cache','hold','infra','poison','probe'].includes(b.type))return reply(400,{})
   let plan=plans[b.q], infra=b.type==='infra'
   let [code,n,cached]=await evaluate(admit,b.id,b.client+':'+b.q+':'+(infra?'i':'m'),b.client,b.type,Date.now(),
    env.CAP||(infra?256:24),env.RATE||(infra?3000:120),plan.hold?JSON.stringify(plan.hold):'',+!!(b.type==='cache'),plan.query||questions[b.q])
   if(cluster && code===1 && +(await redis.wait(1,850))<1)return reply(503,{reason:'unconfirmed'})
   if(!code){res.setHeader('Retry-After',n);return reply(429,{cause:n===60?'rate':'queue'})}
   return reply(code<0?409:code===2?200:202,{depth:n,cached,duplicate:code===2})
  }
  if(req.url==='/finish'){
   if(typeof b.mid!=='string'||!/^\d+-\d+$/.test(b.mid)||typeof b.worker!=='string'||!b.worker.length||b.worker.length>256||
      !b.result||typeof b.result!=='object'||Array.isArray(b.result)||typeof b.result.status!=='string'||!b.result.status)return reply(400,{})
   const job=await r.hGetAll('j:'+b.id)
   if(!job.identity||!job.kind)return reply(404,{})
   if(job.mid!==b.mid)return reply(409,{ok:-1})
   const failure=b.result.status==='failed'
   let v=b.result
   if(job.kind!=='infra'&&!failure){
    const idx=+job.identity.split(':')[1]
    v=reconcile(plans[idx],v)
   }
   const mode=failure?'dead':v.status==='answered'&&!v.partial?'cache':''
   const ok=await evaluate(commit,b.id,b.mid,b.worker,JSON.stringify(v),Date.now(),mode,v.reason||'')
   if(cluster && ok===1 && +(await redis.wait(1,850))<1)return reply(503,{reason:'unconfirmed'})
   if(ok===-2)return reply(404,{ok})
   return reply(ok<0?409:200,{ok})
  }
  if(req.url==='/result'){
   const until=Date.now()+Math.min(60000,b.wait||0)
   do{
    const d=await r.hGetAll('j:'+b.id)
    if(!d.identity)return reply(404,{})
    if(d.value){
     const v=JSON.parse(d.value),cache=+d.cached
     return reply(200,{status:v.status,worker:d.worker,queue:d.start?+d.start-d.created:0,
      attempts:+d.attempts||0,commits:+d.commits,cache,ms:+d.finished-d.created,
      calls:cache?0:v.modelCalls||0,model:cache?0:v.timings?.inferenceMs||0,tokens:cache?0:v.timings?.generated||0,
      refs:v.sources?.map(s=>s.key),points:v.points,echo:v.echo,reason:v.reason,server:v.timings?.server})
    }
    if(Date.now()>=until)return reply(202,{worker:d.owner,attempts:+d.attempts||0})
    await wait(40)
   }while(!res.destroyed)
  }else return reply(404,{})
 }catch(e){console.error(e.name);reply(503,{reason:'broker'})}
}).listen(+env.PORT,env.BIND||'127.0.0.1')
