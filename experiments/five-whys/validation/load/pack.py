from pathlib import Path
import json,sys,gzip,zipfile,hashlib
target=Path('raw');target.mkdir(exist_ok=True)
conf=json.loads(Path('load/config.json').read_text())
for name in sys.argv[1:]:
 assert name in list('FGHI')
 with zipfile.ZipFile(target/(name+'.zip'),'w') as z:
  for part,n in ((name,58),('paced'+name,7)):
   p=Path('runs')/part
   assert len((p/'summary.jsonl').read_text().splitlines())==n
   assert all(json.loads(r)['q'] in conf['mix']+[conf['hold'],conf['cache']] for r in gzip.open(p/'raw.jsonl.gz'))
   for f in ['raw.jsonl.gz','audit.jsonl','summary.jsonl','resources.jsonl','engine.jsonl','service.log']:
    z.writestr(zipfile.ZipInfo(f'runs/{part}/{f}'),(p/f).read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
 print(name,(target/(name+'.zip')).stat().st_size)
