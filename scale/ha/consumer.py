"""Synthetic consumer. Redis 6.2+ group delivery. No fallback to hosted API."""
import json, os, socket, threading, time, uuid
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen, Request
import redis
import sys
env=os.environ
sys.path[:0]=[env['BASE']+'/runner',env['BASE']+'/runner/vendor/fivewhys-agent/src']
from backend import hosted as h
h.BASE=''
h.ensure_model=lambda:False
api=env['LAB_API']
urls=env['LAB_MODEL'].split(',')
assert all(x.startswith('http://127.0.0.1:') or x in ['http://model:9091','http://api:9090'] for x in [api,*urls])
from redis.sentinel import Sentinel
hosts=env.get('REDIS_SENTINELS')
if hosts:
    peers=[(x.split(':')[0],int(x.split(':')[1]) if ':' in x else 26379) for x in hosts.split(',')]
    db=Sentinel(peers,sentinel_kwargs=dict(password=env['LAB_KEY'],socket_timeout=1),password=env['LAB_KEY'],socket_connect_timeout=1,socket_timeout=2,decode_responses=True).master_for('fw')
else:db=redis.Redis(host=env.get('REDIS_HOST','127.0.0.1'),port=int(env.get('REDIS_PORT',6379)),password=env['LAB_KEY'],decode_responses=True)
name=socket.gethostname()+'-'+uuid.uuid4().hex[:8]
lease=int(env.get('LEASE_MS','12000'))
last=0
class Probe(BaseHTTPRequestHandler):
    def do_GET(self):
        live=not Path('/tmp/fail-live').exists()
        ready=time.monotonic()-last<30 and not Path('/tmp/fail-ready').exists()
        self.send_response(200 if live and (self.path=='/live' or ready) else 503)
        self.end_headers()
    def log_message(self,*a):pass
if env.get('PORT'):
    probe=ThreadingHTTPServer((env.get('BIND','127.0.0.1'),int(env['PORT'])),Probe)
    threading.Thread(target=probe.serve_forever,daemon=True).start()
begin=db.register_script("""
local p=redis.call('XPENDING','in','agents',ARGV[1],ARGV[1],1)
if #p==0 or p[1][2]~=ARGV[2] then return 0 end
local function discard()
 redis.call('XACK','in','agents',ARGV[1])
 redis.call('XDEL','in',ARGV[1])
 return 0
end
local function quarantine(error,field,raw)
 -- Write the DLQ entry before removing the source; on failure, keep it retryable.
 redis.call('XADD','dead','*','source','in','mid',ARGV[1],
  'error',error,'field',field,'raw',cjson.encode(raw))
 return discard()
end
-- Inspect the original field/value pairs before looking up the job hash.
-- A Redis client dictionary loses repeated keys (the last job wins).
local entry=redis.call('XRANGE','in',ARGV[1],ARGV[1])
if #entry~=1 then return discard() end
local raw=entry[1][2]
local fields={}
for i=1,#raw,2 do
 local field=raw[i]
 if fields[field]~=nil then
  return quarantine('duplicate_field',field,raw)
 end
 fields[field]=raw[i+1]
end
if not fields.job or fields.job=='' then
 return quarantine('missing_job','job',raw)
end
-- The supplied job key must agree with the authenticated stream record.
-- Do not remove a message that may belong to some other live job.
if 'j:'..fields.job~=KEYS[1] then return 0 end
if redis.call('EXISTS',KEYS[1])==0
 or redis.call('HEXISTS',KEYS[1],'identity')==0
 or redis.call('HEXISTS',KEYS[1],'value')==1 then return discard() end
local mid=redis.call('HGET',KEYS[1],'mid')
if not mid then
 -- Older admissions have no mid; bind only their original stream record.
 if redis.call('HGET',KEYS[1],'identity')==''
  or not fields.created or fields.created==''
  or fields.created~=redis.call('HGET',KEYS[1],'created')
  or not fields.kind or fields.kind==''
  or fields.kind~=redis.call('HGET',KEYS[1],'kind')
  or not fields.q or fields.q=='' then return discard() end
 redis.call('HSET',KEYS[1],'mid',ARGV[1])
elseif mid~=ARGV[1] then
 -- A present, different mid belongs to another admission and cannot be rebound.
 return discard()
end
redis.call('HSET',KEYS[1],'owner',ARGV[2],'start',ARGV[3])
return redis.call('HINCRBY',KEYS[1],'attempts',1)
""")
# Redis 6.2 can claim a deleted entry as [None, None] without removing its PEL row.
discard_deleted=db.register_script("""
local pending=redis.call('XPENDING','in','agents',ARGV[1],ARGV[2],10,ARGV[3])
local removed=0
for _,p in ipairs(pending) do
 if p[2]==ARGV[3] and #redis.call('XRANGE','in',p[1],p[1])==0 then
  removed=removed+redis.call('XACK','in','agents',p[1])
 end
end
return removed
""")
def consume(mid,j):
    # A malformed stream entry may have no job field at all. The Lua script
    # quarantines it using the original stream payload, without a job lookup.
    job=j.get('job') or ''
    num=begin(keys=['j:'+job],args=[mid,name,int(time.time()*1000)])
    if not num:return
    if env.get('PORT'):print(json.dumps(dict(event='claim',job=job,worker=name,attempt=num)),flush=True)
    if j['kind']=='probe' and num==1:time.sleep(23)
    try:
        if num>2 or j['kind']=='poison':raise ValueError('exhausted')
        if j['kind']=='infra':
            result={'status':'ack','echo':job}
        else:
            slot=(db.incr('balance')-1)%len(urls) if len(urls)>1 else 0
            h.MODEL_ORIGIN=urls[slot]
            timings={'server':slot}
            def inference(url,data,**kw):
                assert url==urls[slot]+'/v1/chat/completions'
                out=original(url,data,timeout=min(20,lease/1100))
                timings['generated']=out['usage']['completion_tokens']
                return out
            h.send=inference
            result=h.run(dict(question=j['q'],service='주문 서비스',period='전체 기간'),lambda *_:None,timings)
            if result['status']=='failed':raise RuntimeError(result['reason'])
    except Exception as exc:
        print(json.dumps(dict(event='error',worker=name,job=job,attempt=num,reason=type(exc).__name__)),flush=True)
        if num<2:return
        result=dict(status='failed',reason=type(exc).__name__)
    response=original(api+'/finish',dict(id=job,mid=mid,worker=name,result=result),headers={'X-Lab':env['LAB_KEY']},timeout=8)
    if env.get('PORT'):print(json.dumps(dict(event='finish',worker=name,job=job,stored=response['ok'],status=result['status'])),flush=True)
"""Fail over only before the request body is sent. Limit to lab headless Services."""
import http.client, random, socket, json

def routed(send):
    def call(url,data,timeout=15,headers=None):
        peers={'http://api:9090':('api-peers',9090),'http://model:9091':('model-peers',9091)}
        root='/'.join(url.split('/')[:3])
        if root not in peers:
            return send(url,data,timeout,headers)
        host,port=peers[root]
        nodes=list({entry[4][0] for entry in socket.getaddrinfo(host,port,socket.AF_INET,socket.SOCK_STREAM)})
        random.shuffle(nodes)
        for ip in nodes:
            c=http.client.HTTPConnection(ip,port,timeout=.32)
            try:c.connect()
            except OSError:
                c.close()
                continue
            try:
                c.sock.settimeout(timeout)
                c.request('POST',url[len(root):],json.dumps(data).encode(),{'Content-Type':'application/json',**(headers or {})})
                res=c.getresponse()
                if res.status!=200:raise OSError('lab HTTP '+str(res.status))
                return json.load(res)
            finally:c.close()
        raise ConnectionError('No reachable endpoint')
    return call

original=routed(h.send) if hosts and env.get('BIND')=='0.0.0.0' else h.send
def loop():
    global last
    cursor='0-0'
    check=0
    while True:
        try:
            rows=[]
            if time.monotonic()>=check:
                check=time.monotonic()+.3
                start=cursor
                cursor,rows,*_=db.xautoclaim('in','agents',name,lease,cursor,count=1)
                if any(mid is None or fields is None for mid,fields in rows):
                    # COUNT 1 scans at most ten PEL rows; retain that cursor window.
                    discard_deleted(args=[start,'+' if cursor=='0-0' else '('+cursor,name])
                    rows=[(mid,fields) for mid,fields in rows if mid is not None and fields is not None]
            if not rows:
                batch=db.xreadgroup('agents',name,{'in':'>'},count=1,block=250)
                rows=batch[0][1] if batch else []
            last=time.monotonic()
            for mid,j in rows:consume(mid,j)
        except Exception as exc:
            print('queue',type(exc).__name__,str(exc)[:90],flush=True)
            time.sleep(.3)
if __name__=='__main__':
    loop()
