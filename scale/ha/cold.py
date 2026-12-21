"""Isolated process cold starts. No remote calls. Start one real Qwen instance per trial."""
import os,sys,json,subprocess as sp,hashlib,time,tempfile,shutil,uuid,threading
from pathlib import Path
here=Path(__file__).resolve().parent
base=Path(os.environ['BASE']).resolve()/'runner'
questions=['주문 연동부가 상류 서버의 응답을 기다리다 끊긴 건 어느 배포와 관련 있어? (개발자 테스트)','주문 연동부가 상류 서버의 응답을 기다리다 끊긴 건 어느 배포와 관련 있어? (개발자 테스트)','커넥션 풀 고갈과 캐시 스탬피드 차이?','주문 504 원인?','주문 서비스 장애의 매출 손실이 얼마야?']
if os.getenv('REWRITTEN')=='1':
 # Output from decide(assess, question, null, true). Never sent to a hosted worker.
 questions[:2]=['주문 서비스 게이트웨이 장애 원인 조사 · 주문 연동부가 게이트웨이 연동 대상의 응답을 기다리다 끊긴 건 어느 배포와 관련 있어? (개발자 테스트) 게이트웨이 장애 원인 조사']*2
if len(sys.argv) in (1,3):
 for i in (range(3) if len(sys.argv)==1 else [int(sys.argv[2])]):
  for version in ([sys.argv[1]] if len(sys.argv)==3 else ['v19','v20'] if i%2==0 else ['v20','v19']):
   with tempfile.TemporaryDirectory() as folder:
    d=Path(folder)
    shutil.copytree(base/'backend',d/'backend',ignore=shutil.ignore_patterns('__pycache__'))
    if version!='v19':shutil.copytree(here/'adapter/backend',d/'backend',dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
    if version=='copy-weights':
     f=d/'backend/hosted.py'
     f.write_text(f.read_text().replace('"--mmap"','"--no-mmap"'))
    if version in {'serial-wide','wide','serial-no-poll'}:
     f=d/'backend/hosted.py'
     src=f.read_text().replace('"--no-warmup",','"--no-warmup", "--poll", "0", "-tb", "1",')
     if version.endswith('wide'):
      src=src.replace('"64",','"128",').replace('"32",','"128",')
     f.write_text(src)
    (d/'vendor').symlink_to(base/'vendor',target_is_directory=True)
    env=dict(os.environ,OPENBLAS_NUM_THREADS='1',QWEN_SIZE='0.5',INFERENCE_SLOTS='2',LOCAL_QWEN_PORT='21722',PYTHONDONTWRITEBYTECODE='1',NO_PROXY='*',FIVEWHYS_LOCAL_ENABLED='1')
    env.pop('FIVEWHYS_WORKER_KEY',None);env.pop('DESK_EMBEDDING_URL',None)
    sp.run([sys.executable,__file__,folder,version,str(i),str(time.perf_counter())],check=True,env=env,timeout=220)
else:
 d,version,rep,t0=sys.argv[1:];t0=float(t0)
 sys.path[:0]=[d,str(base/'vendor/fivewhys-agent/src')]
 t=time.perf_counter()
 from backend import hosted as h
 imports=h.ms(t)
 h.BASE='http://127.0.0.1:1/'
 if version=='no-prefix':h.valid_prefix=lambda:False
 h.queue=lambda *args:None
 if version not in ('v19','serial-wide','serial-no-poll'):threading.Thread(target=h.prepare_engine,daemon=True).start()
 for i,q in enumerate(questions):
  t=time.perf_counter()
  timings={}
  result=h.run(dict(question=q,service='주문 서비스',period='전체 기간'),lambda *_:None,timings)
  wall=h.ms(t if i else t0)
  output={k:result.get(k) for k in ['status','reason','modelCalls','summary','points','sources']}
  print(json.dumps(dict(version=version,rep=int(rep),q=i,wall=wall,imports=imports,status=result['status'],calls=result.get('modelCalls'),timings=timings,cgroupPeak=int(Path('/sys/fs/cgroup/memory.peak').read_text()) if len(sys.argv)>1 and Path('/sys/fs/cgroup/memory.peak').is_file() and os.environ.get('BASE')=='/lab/base' else None,digest=hashlib.sha256(json.dumps(output,sort_keys=True,ensure_ascii=False).encode()).hexdigest())),flush=True)
 h.shutdown()
