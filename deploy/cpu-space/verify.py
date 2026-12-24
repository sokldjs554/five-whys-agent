import json,urllib.request as u,time,sys
from pathlib import Path
url=sys.argv[1].rstrip('/')
d=Path(sys.argv[2]);d.mkdir(exist_ok=True)
def call(path,method='GET'):
 t=time.perf_counter()
 with u.urlopen(u.Request(url+path,method=method),timeout=90) as r:
  return json.load(r),round(time.perf_counter()-t,3)
h,dt=call('/health')
print('health',h,dt)
assert h['source']=='11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb'
for code in json.loads(Path("menu.json").read_text()):
 row,dt=call('/investigate/'+code,'POST')
 r=row['result']
 print(code,dt,r['status'],r.get('modelCalls'),r.get('validatedCalls'),r.get('reason'))
 assert row['route']==code and r.get('revision')==h['source']
 assert r["modelCalls"]==1 and r["validatedCalls"]>=2 and r["reason"]=="verified" and r["sources"] and r["status"]=="answered"
 (d/(code+'.json')).write_text(json.dumps(dict(row,elapsed=dt),ensure_ascii=False))
