"""Independent integration check of the repository LangGraph and real MCP stdio path."""
from pathlib import Path
import os,sys,asyncio,json,time
base=Path(os.environ.get("BASE",Path(__file__).resolve().parents[2]/'base')).resolve()
sys.path[:0]=[str(base/'runner'),str(base/'runner/vendor/fivewhys-agent/src')]
os.environ.update(QWEN_SIZE='0.5',QWEN_HOME=os.environ.get('QWEN_HOME',str(base/'runner/runtime')),LOCAL_QWEN_PORT='19849',NO_PROXY='*',FIVEWHYS_LOCAL_ENABLED='1')
os.environ.pop('DESK_EMBEDDING_URL',None)
from backend import hosted as h
from backend.phase import CompactPlanner,prepare
from fivewhys.desk.engine import investigate
async def step(question):
 class Planner:
  last_usage={}
  async def __call__(self,q,specs):
   job=prepare(dict(question=q,service="주문 서비스"),h.MODEL)
   assert job and job['question']==q
   t=time.perf_counter()
   result=await asyncio.to_thread(h.send,h.MODEL_ORIGIN+'/v1/chat/completions',job['payload'],timeout=60)
   plan=CompactPlanner(job,dict(completion=result,elapsed=round(1000*(time.perf_counter()-t),3)),h.MODEL)
   calls=await plan(q,specs)
   self.last_usage=plan.last_usage
   return calls
 return await investigate(question,planner=Planner(),timeout_seconds=75)
try:
 h.ensure_model()
 for i in range(3):
  for question in ['주문 서비스 게이트웨이 응답 지연 원인 분석','커넥션 풀 고갈 보고서와 캐시 스탬피드 보고서 비교','결제 서비스의 장애로 잃은 매출이 얼마인가요?']:
   t=time.perf_counter()
   result=asyncio.run(step(question))
   print(json.dumps(dict(rep=i+1,ms=round((time.perf_counter()-t)*1000,2),q=question,result=result),ensure_ascii=False),flush=True)
finally:h.shutdown()
