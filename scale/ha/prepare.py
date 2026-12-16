from pathlib import Path
s=Path('gateway.mjs').read_text()
s=s[:s.index('const r=createClient')] + """import Redis from 'ioredis'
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
""" + s[s.index("try{await r.xGroupCreate"):]
s=s.replace("if(!code){","""if(cluster && code===1 && +(await redis.wait(1,850))<1)return reply(503,{reason:'unconfirmed'})
   if(!code){""").replace("if(req.url==='/stats')","""if(req.url==='/stats')""")
s=s.replace("return reply(ok<0?409:200,{ok})","""if(cluster && ok===1 && +(await redis.wait(1,850))<1)return reply(503,{reason:'unconfirmed'})
   return reply(ok<0?409:200,{ok})""").replace("console.error(e.message.slice(0,120));reply(500,{})","console.error(e.name);reply(503,{reason:'broker'})")
s=s.replace("../experiments/","../../experiments/")
s=s.replace("'infra','poison'","'infra','poison','probe'")
Path('ha/gateway.mjs').write_text(s)
s=Path('consumer.py').read_text().replace("db=redis.Redis(", """from redis.sentinel import Sentinel
hosts=env.get('REDIS_SENTINELS')
if hosts:
    peers=[(x.split(':')[0],int(x.split(':')[1]) if ':' in x else 26379) for x in hosts.split(',')]
    db=Sentinel(peers,sentinel_kwargs=dict(password=env['LAB_KEY'],socket_timeout=1),password=env['LAB_KEY'],socket_connect_timeout=1,socket_timeout=2,decode_responses=True).master_for('fw')
else:db=redis.Redis(""")
s=s.replace('lease=int','lease=int')
s=s.replace("if Path('/tmp/hold-claim').exists():time.sleep(20)","if j['kind']=='probe' and num==1:time.sleep(23)")
s=s.replace('original=h.send',Path('ha/connect.py').read_text()+"\noriginal=routed(h.send) if hosts and env.get('BIND')=='0.0.0.0' else h.send")
Path('ha/consumer.py').write_text(s)
