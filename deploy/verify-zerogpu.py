"""Seven public fixtures only. No production traffic, login or DB connection."""
import json, sys, time, urllib.request as http, re
from pathlib import Path
from datetime import datetime,timezone
root = 'https://ghqrh-five-whys-investigator.hf.space'
endpoint = root + '/gradio_api/call/investigate'
codes = ['gateway','pool','sql','demo0','demo1','demo2','demo3']
def get_result(route):
    if route not in codes: raise ValueError(route)
    start = time.perf_counter()
    req=http.Request(endpoint,headers={'Content-Type':'application/json'},data=json.dumps({'data':[route]}).encode())
    with http.urlopen(req,timeout=30) as res:
        event=json.load(res)['event_id']
    if not re.fullmatch('[a-f0-9]{32}',event): raise ValueError('Invalid event id')
    accepted=time.perf_counter()-start
    with http.urlopen(endpoint+'/'+event,timeout=75) as stream:
        typ=None
        for line in stream:
            if time.perf_counter()-start>90: raise TimeoutError(route)
            if line.startswith(b'event:'):typ=line[6:].decode().strip()
            if line.startswith(b'data:') and typ=='error':raise RuntimeError(line[5:260])
            if line.startswith(b'data:') and typ=='complete':
                obj=json.loads(line[5:])[0]
                obj['wallSeconds']=round(time.perf_counter()-start,3)
                obj['ticketSeconds']=round(accepted,3)
                obj['measuredUTC']=datetime.now(timezone.utc).isoformat()
                return obj
    raise RuntimeError('No final event')
def validate(obj,code):
    r=obj['result']
    u=r['steps'][0]['data']['model_usage']
    assert obj['route']==code and obj['device'].startswith('NVIDIA ') and u['device']==obj['device']
    assert obj['revision']=='7ae557604adf67be50417f59c2c2f167def9a775' and u['backend']=='transformers'
    assert r['revision']=='11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb'
    assert r['status']=='answered' and r['reason']=='verified' and r['modelCalls']==1
    assert r['modelVersion']=='qwen2.5-0.5b-instruct' and r['graph']=='langgraph+mcp-memory'
    assert r['validatedCalls']>=2 and r['sources'] and r['timings']['inferenceMs']>0
    print(code,obj['device'],obj['wallSeconds'],r['timings']['inferenceMs'],u['choice'],r['validatedCalls'],[s['key'] for s in r['sources']],flush=True)
if __name__=='__main__':
    output=Path(sys.argv[1]); output.mkdir(exist_ok=True)
    for code in sys.argv[2:] or codes[:1]:
        if code not in codes: raise ValueError(code)
        dest=output/(code+'.json')
        if dest.exists(): raise FileExistsError(dest)
        row=get_result(code)
        dest.write_text(json.dumps(row,ensure_ascii=False,indent=2)+'\n')
        validate(row,code)
