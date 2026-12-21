"""Measure document encoding, query embedding, candidate retrieval and section reranking."""
import os,sys,time,json
from pathlib import Path
sys.path.insert(0,str(Path(os.environ["BASE"])/"runner/vendor/fivewhys-agent/src"))
from fivewhys.pipeline import LogStore,build_retriever
from fivewhys.rag.served import ServedEmbedder
from fivewhys.rag.embedder import HashingEmbedder
timer=time.perf_counter_ns
events=[]
def timed(fn):
    def wrapper(self,arg):
        t=timer()
        result=fn(self,arg)
        events.append(((timer()-t)/1e6,len(arg) if isinstance(arg,list) else 1))
        return result
    return wrapper
ServedEmbedder.embed_many=timed(ServedEmbedder.embed_many)
HashingEmbedder.embed=timed(HashingEmbedder.embed)
queries=['연결 대기 타임아웃 주문','게이트웨이 upstream timeout','DB pool exhaustion','SQL 지연 slow query','동시 만료 캐시 장애','커넥션 풀 고갈']
for rep in range(3):
 for mode in ['hash','onnx']:
    if mode=='hash':os.environ.pop('DESK_EMBEDDING_URL',None)
    else:os.environ['DESK_EMBEDDING_URL']='http://127.0.0.1:19842/embeddings'
    store=LogStore(':memory:')
    events.clear()
    t=timer()
    r=build_retriever(store)
    print(json.dumps(dict(rep=rep,mode=mode,buildMs=(timer()-t)/1e6,docMs=sum(x for x,n in events),docs=sum(n for x,n in events),batches=len(events))),flush=True)
    for i,q in enumerate(queries):
        for k in ([4,8] if (i+rep)%2 else [8,4]):
            events.clear()
            t=timer()
            rows=r.search(q,k=k)
            t2=timer()
            ranked=sorted(rows,key=lambda x:(x.section not in ('근본 원인','요약'),-x.score))
            t3=timer()
            print(json.dumps(dict(rep=rep,mode=mode,i=i,k=k,returned=len(rows),queryMs=sum(x for x,n in events),searchMs=(t2-t)/1e6,sortUs=(t3-t2)/1e3,encoded=sum(n for x,n in events))),flush=True)
