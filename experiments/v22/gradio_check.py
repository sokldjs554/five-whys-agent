import json,sys,gradio_client
sys.path.insert(0,'zerogpu')
from app import demo, questions
out=[]
try:
 demo.queue(max_size=8,default_concurrency_limit=1).launch(prevent_thread_lock=True,share=False,server_name="127.0.0.1",server_port=17872,quiet=True)
 client=gradio_client.Client("http://127.0.0.1:17872/",verbose=False)
 for q in questions:
  row=client.predict(q,api_name="/probe")
  print(row,flush=True)
  assert row["dimension"]==384 and abs(row["norm"]-1)<1e-4 and row["device"]=="cpu"
  out.append(row)
finally:
 demo.close()
open("results/gradio-cpu.json","w").write(json.dumps(out,indent=2)+"\n")
