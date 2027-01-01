"""Single synthetic investigation. No cookies, no redirects, no live users."""
import json, sys, time, http.client
host=sys.argv[1] if len(sys.argv)>1 else 'fw-lab'
assert host in ('fw-lab','127.0.0.1')
def call(method,path):
    client=http.client.HTTPConnection(host,7860,timeout=90)
    client.request(method,path)
    response=client.getresponse()
    assert response.status==200,(path,response.status)
    return json.load(response)
health=call('GET','/health')
assert health['ready'] and health['source']=='11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb'
start=time.monotonic()
job=call('POST','/investigate/gateway')
r=job['result']
assert job['boot']==health['boot'] and r['revision']==health['source']
assert r['status']=='answered' and r['reason']=='verified'
assert r['modelVersion']=='qwen2.5-0.5b-instruct' and r['modelCalls']==1
assert r['validatedCalls']>=2 and r['graph']=='langgraph+mcp-memory'
assert r['timings']['dispatch']=='redis-streams'
keys=sorted(i['key'] for i in r['sources'])
assert {'log:1913','change:2'}.issubset(keys) and any(k.startswith('doc:2025-11-14-db-connection-pool:') for k in keys)
print(json.dumps(dict(boot=job['boot'],source=health['source'],model=r['modelVersion'],
    calls=r['modelCalls'],checked=r['validatedCalls'],citations=keys,
    inferenceMs=r['timings']['inferenceMs'],elapsedMs=round((time.monotonic()-start)*1000),
    dispatch=r['timings']['dispatch'],status=r['status'])))
