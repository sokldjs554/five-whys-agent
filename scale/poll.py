import os,sys,time
env=os.environ
sys.path[:0]=[env['BASE']+'/runner',env['BASE']+'/runner/vendor/fivewhys-agent/src']
from backend import hosted as h
h.BASE=env['LAB_API']+'/api/worker/'
h.MODEL_ORIGIN=env['LAB_MODEL']
assert h.BASE.startswith('http://127.0.0.1:') and h.MODEL_ORIGIN.startswith('http://127.0.0.1:')
h.ensure_model=lambda:False
original=h.send
def send(url,data,**kw):
    global tokens
    if url.endswith('complete'):
        data['result']['timings'].update(worker=str(os.getpid()),generated=tokens)
    out=original(url,data,**kw)
    if url.endswith('completions'):tokens=out['usage']['completion_tokens']
    return out
h.send=send
while True:
    job=h.queue('claim',dict(boot='lab',slots=min(2,int(env['WORKERS'])))).get('job')
    if not job:time.sleep(.05);continue
    tokens=0
    if int(env['SLOTS']):h.process(job)
    else:
        h.queue('complete',dict(id=job['id'],lease=job['lease'],result=dict(status='answered',echo=job['id'],timings={},sources=[],steps=[],points=[])))
