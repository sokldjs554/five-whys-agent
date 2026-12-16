"""Clean single-Redis reference on a separate runner with the same offered 0.5 QPS."""
from test import *
exec(Path('ha/faults.py').read_text().split("state('before')")[0])
state('baseline')
batch('before')
begin=clock()
event('start',duration=duration,interval=interval)
threading.Thread(target=monitor,daemon=True).start()
try:
 load()
 pool.shutdown()
 event('sustained',seconds=seconds(begin),n=len(pending))
 assert len(pending)==1801 and all(f.result() for f in pending) and not aborted
finally:stop.set()
state('final')
