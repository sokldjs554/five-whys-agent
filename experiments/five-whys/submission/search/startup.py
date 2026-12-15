"""Local model files. Measure initialization apart from HTTP process readiness."""
import time,os,asyncio,json
from fivewhys.desk.embedding_service import app,lifespan,encode,Batch
async def measure():
 for i in range(3):
    t=time.perf_counter()
    async with lifespan(app):
        loaded=time.perf_counter()
        encode(Batch(texts=['DB 오류']))
        first=time.perf_counter()
        encode(Batch(texts=['DB 오류']))
        print(json.dumps(dict(rep=i,loadMs=(loaded-t)*1000,firstMs=(first-loaded)*1000,laterMs=(time.perf_counter()-first)*1000)))
        del app.state.encoder
asyncio.run(measure())
