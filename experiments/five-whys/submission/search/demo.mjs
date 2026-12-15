// Simulate exactly the public demonstration steps with the V18 adapter and local Qwen.
import {readFileSync} from 'node:fs';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
const questions=readFileSync('DEMO.md','utf8').split('\n').filter(x=>/^[123]\. /.test(x)).map(x=>x.slice(3));
assert.equal(questions.length,3);
const root=resolve(process.env.BASE);
const env={...process.env,BASE:root,EXPERIMENT:'5',MODEL_PORT:'19981',PYTHONDONTWRITEBYTECODE:'1'};
delete env.PRIVATE;
delete env.EXTRA;
const py=spawn(process.env.RUNPY,['-c',`
import json,sys,os
from pathlib import Path
os.environ.update(LOCAL_QWEN_PORT='19981',QWEN_SIZE='0.5',FIVEWHYS_LOCAL_ENABLED='1',NO_PROXY='*')
os.environ.pop('DESK_EMBEDDING_URL',None)
base=Path(os.environ["BASE"])
sys.path[:0]=[str(base/'runner'),str(base/'runner/vendor/fivewhys-agent/src')]
from backend import hosted as h
import subprocess
node=subprocess.Popen(['node',str(Path('search/bench.mjs').resolve())],cwd=base,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
def rpc(**kw):
 node.stdin.write(json.dumps(kw)+chr(10));node.stdin.flush()
 return json.loads(node.stdout.readline())
try:
 for n,q in enumerate(json.loads(sys.argv[1])):
    r=rpc(question=q,refresh=True)
    if 'job' in r:
        j=r['job']
        data=h.run(j,lambda *_:None,{})
        r=rpc(id=j['id'],lease=j['lease'],result=data)
    answer=r['out'];records=answer.get('sources',[])
    assert answer['release']=='V18'
    assert answer['status']==('held' if n==2 else 'answered')
    assert answer['modelCalls']==int(n!=2)
    if n==0: assert any('504' in row['raw'] for row in records)
    if n==1: assert len(records)==2 and '공통점' in str(answer['points'])
    if n==2: assert not records
    print(json.dumps(dict(case=n+1,status=answer['status'],modelCalls=answer['modelCalls'],refs=[r['key'] for r in records])))
finally:
 node.stdin.close();node.wait();h.shutdown()
`,JSON.stringify(questions)],{env,stdio:'inherit'});
assert.equal((await once(py,'exit'))[0],0);
