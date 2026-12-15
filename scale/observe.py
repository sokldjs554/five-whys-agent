"""Public, read-only samples. No visits, jobs, cookies or worker wake-up."""
import json,time,datetime,urllib.request
url="https://five-whys-ai.ykh13571.chatgpt.site/api/availability"
start=time.monotonic()
for i in range(31):
 time.sleep(max(0,start+i*60-time.monotonic()))
 t=time.monotonic()
 a=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
 try:
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'FiveWhys-CheckBot','Cache-Control':'no-cache'}),timeout=10) as r:
   x=json.load(r)
   a.update(http=r.status,release=x.get('release'),db=x.get('db'),recent=x.get('workerRecent'))
 except Exception as e:a.update(error=type(e).__name__)
 print(json.dumps(dict(**a,ms=round(1000*(time.monotonic()-t),1))),flush=True)
