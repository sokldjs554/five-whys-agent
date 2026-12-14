"""Package only measured synthetic localhost outputs. Never pass an operational database."""
from pathlib import Path
import json, gzip, zipfile, hashlib, sys, re
root=Path(sys.argv[1] if len(sys.argv)>1 else 'runs')
dst=Path(sys.argv[2] if len(sys.argv)>2 else 'results/raw')
dst.mkdir(parents=True,exist_ok=True)
config=json.loads((Path(__file__).parent/'lab/config.json').read_text())
allowed={*config['mix'],config['hold'],config['cache']}
groups={**{k:[k] for k in 'ABCDE'},'rates':['paced'+k for k in 'ABCDE']+['window'],'soak':['stable'],'admission':['expanded','cap6','cap12','cap20'],'recovery':['recovery','fenced'],'repeat':['recovery2','recovery3','drain'],'controls':['redis','polling','trial1','trial2']+['cold'+str(i) for i in (1,2,3)]+['prefix'+str(i) for i in (1,2,3)]}
if len(sys.argv)>3:groups={k:groups[k] for k in sys.argv[3:]}
for key,names in groups.items():
 with zipfile.ZipFile(dst/(key+'.zip'),'w') as z:
  for name in names:
   folder=root/name
   assert all(json.loads(row)['q'] in allowed for row in gzip.open(folder/'raw.jsonl.gz'))
   for file in ['raw.jsonl.gz','audit.jsonl','resources.jsonl','engine.jsonl','summary.jsonl','service.log']+(['retry.jsonl'] if name=='fenced' else []):
    p=folder/file
    data=p.read_bytes()
    unpacked=gzip.decompress(data) if file.endswith('.gz') else data
    assert not re.search(rb'(?i)authorization:|bearer |__Host-fw|\.chatgpt\.site|recheck_invite|FIVEWHYS_WORKER_KEY|@gmail\.',unpacked),p
    z.writestr(zipfile.ZipInfo(f'runs/{name}/{file}'),data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
 print(key,(dst/(key+'.zip')).stat().st_size)
(dst/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in sorted(dst.glob('*.zip'))))
