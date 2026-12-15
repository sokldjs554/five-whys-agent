"""Only local process smoke tests or the isolated lab namespace. No public fallback."""
import os,threading,time
from urllib.request import urlopen
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from backend import hosted as h
h.BASE=os.environ['LAB_API']+'/api/worker/'
h.MODEL_ORIGIN=os.environ['LAB_MODEL']
assert h.KEY and h.BASE in ('http://127.0.0.1:19950/api/worker/','http://api:9090/api/worker/')
assert h.MODEL_ORIGIN in ('http://127.0.0.1:19951','http://model:9091')
h.ensure_model=lambda:False
h.prefix_enabled=False
last=0
class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        ready=time.monotonic()-last<120
        self.send_response(200 if self.path=='/live' or ready else 503)
        self.end_headers()
    def log_message(self,*args):pass
server=ThreadingHTTPServer((os.getenv('BIND','127.0.0.1'),int(os.environ['PORT'])),Health)
threading.Thread(target=server.serve_forever,daemon=True).start()
while True:
    try:
        with urlopen(h.MODEL_ORIGIN+'/health',timeout=2):pass
        job=h.queue('claim',dict(boot='separate',slots=2)).get('job')
        last=time.monotonic()
        if job:h.process(job)
        else:time.sleep(.4)
    except Exception as e:
        print(type(e).__name__,flush=True)
        time.sleep(1)
