"""Offline adapter. Read-only MCP. Rerank validated records without modifying their text."""
import re
from contextvars import ContextVar
from fivewhys.desk import mcp_tools
from fivewhys.desk.evidence import BASE_TIME, WINDOW_START, WINDOW_END, timestamp, log_observation
from backend.phase import CompactPlanner
from ranking import rank_events, Scope
from time import perf_counter_ns
from collections import Counter
stats=Counter()
incident=Scope('order-service',BASE_TIME,WINDOW_START,WINDOW_END)

context=ContextVar('query',default='')
def channel(q):
 if re.search(r'gateway|게이트웨이|504|프록시|관문|중계|앞단|upstream',q,re.I):return 'api-gateway'
 if re.search(r'slow query|슬로우|customer_ref',q,re.I):return 'mysql'
 if re.search(r'Hikari|커넥션|연결 풀|connection pool',q,re.I):return 'order-service'
 return None

def rank(name,rows,query,strict):
 # No record IDs, answer labels, or document names are used for ranking.
 if not rows:return []
 if name=='search_past_incidents':
  return sorted(rows,key=lambda x:(x['section'] not in ('근본 원인','요약'), -x['score']))
 symptom=channel(query)
 def matched(r):
  return (symptom is None or r['service']==symptom) and log_observation(r)
 return rank_events(rows,incident,changes=name=='list_change_events',matches=matched,strict=strict)
def install(level):
 """Called once in each experimental process, after selecting its profile."""
 original=CompactPlanner.__call__
 read=mcp_tools.read_rows
 async def plan(self,q,specs):
  context.set(q)
  calls=await original(self,q,specs)
  if level==1:return calls
  for call in calls:
   if call['tool']=='search_logs':
    service=channel(q)
    if service:
     call['input'].update(service=service,query={'api-gateway':'upstream timeout','mysql':'slow query customer_ref','order-service':'HikariPool'}[service])
   elif call['tool']=='search_past_incidents':
    original_query=call['input']['query']
    # Expand only within the selected incident scenario. Do not supply a document name.
    vocabulary={'mysql':'SQL 지연 slow query','api-gateway':'upstream timeout 게이트웨이','order-service':'커넥션 풀 대기 HikariPool'}
    terms=' '.join(dict.fromkeys((original_query+' 주문 서비스 '+vocabulary.get(channel(q),'지연')).split()))
    call['input'].update(query=terms[:200],k=4 if level==2 else 8)
  return calls
 async def ordered(session,call,result_hook=None):
  rows=await read(session,call,result_hook)
  t=perf_counter_ns()
  key=call['tool']
  # Reject contradictory payloads before discarding out-of-scope rows.
  seen={}
  for r in rows:
   ident=r.get('id',(r.get('doc'),r.get('section')))
   if seen.setdefault(ident,r)!=r:raise mcp_tools.DeskError('conflict')
  result=rank(key,rows,context.get(),level!=1)
  stats['rank_us']+=(perf_counter_ns()-t)/1000
  stats['rows']+=len(rows)
  return result
 CompactPlanner.__call__=plan
 mcp_tools.read_rows=ordered
