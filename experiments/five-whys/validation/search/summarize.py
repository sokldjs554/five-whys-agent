"""Aggregate evaluation pairs. Only aggregates are returned. Run privately on a local snapshot."""
import json, sys, statistics, collections
def summarize(d):
 inv=d['recheck_invite'];scores=d['recheck_score'];jobs={j['id']:j for j in d['jobs']}
 assert len({i['slot'] for i in inv})==len(inv)
 paired=[i for i in inv if i.get('original') and i.get('confirmed')]
 assert len({i['original'] for i in paired})==len(paired)
 assert len({i['run'] for i in paired if i['run']})==sum(bool(i['run']) for i in paired)
 assert len({s['request'] for s in scores})==len(scores)
 rows=[];types=collections.Counter();seen=0
 for i in paired:
  old=jobs[i['original']]
  history=sorted([s for s in scores if s['slot']==i['slot']],key=lambda s:s['revision'])
  if not history:continue
  seen+=len(history);new=jobs[i['run']]
  assert [s['revision'] for s in history]==list(range(1,len(history)+1))
  assert all(s['run']==new['id'] and s['created']>=new['finished'] for s in history)
  assert new['created']>=i['confirmed'] and new['category']=='recheck' and old['question']==new['question']
  v=json.loads(history[-1]['scores'])
  assert len(v)==5 and all(type(a)==int and 1<=a<=5 for a in [old['rating'],*v])
  rows.append([old['rating'],*v])
  result=new.get('answer_projection') or json.loads(new['result'])
  types['partial' if result.get('partial') else new['status']]+=1
 assert seen==len(scores)
 return dict(invites=len(inv),matched=len(paired),submitted=len(rows),missing=len(inv)-len(rows),revisions=len(scores)-len(rows),duplicates=sum(i['duplicates'] for i in inv),states=dict(types),up=sum(n>o for o,n,*_ in rows),equal=sum(n==o for o,n,*_ in rows),down=sum(n<o for o,n,*_ in rows),scores={k:dict(mean=statistics.mean(col),counts1to5=[col.count(i) for i in range(1,6)]) for k,col in zip(['initial','overall','accuracy','relevance','clarity','nextSteps'],zip(*rows))})
if __name__=='__main__': print(json.dumps(summarize(json.load(open(sys.argv[1]))),indent=2))
