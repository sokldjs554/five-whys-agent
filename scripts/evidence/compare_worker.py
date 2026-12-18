"""Local only. Run from the staged V20 runner with PYTHONPATH=$PWD:$PWD/src."""
import json, os, socket
os.environ.pop("FIVEWHYS_WORKER_KEY", None)
os.environ.update(QWEN_SIZE="0.5", INFERENCE_SLOTS="1", NO_PROXY="*",FIVEWHYS_LOCAL_ENABLED="1")
with socket.socket() as sock:
    sock.bind(("127.0.0.1",0))
    os.environ["LOCAL_QWEN_PORT"]=str(sock.getsockname()[1])
from backend import hosted as h
h.BASE="http://127.0.0.1:1/"
def blocked(*args,**kwargs):
    raise RuntimeError("remote queue disabled")
h.queue=blocked
try:
    for q in ["주문 서비스 HTTP 504 오류 원인을 조사해 줘.","주문 서비스 요청 15042의 장애 원인을 조사해 줘.","주문 서비스 request_id=504의 장애 원인을 조사해 줘.","주문 서비스 요청 번호 504의 장애 원인을 조사해 줘.","추천 서비스 504 오류 원인을 조사해 줘.","요청 15042의 장애 원인을 조사해 줘.","주문 서비스의 커넥션 풀 장애는 어느 배포와 관련이 있어?","커넥션 풀 고갈 보고서와 캐시 스탬피드 보고서의 근본 원인을 비교해 줘."]:
        times={}
        result=h.run(dict(question=q,service="전체 서비스",period="전체 기간"),lambda *args:None,times)
        print(json.dumps(dict(question=q,model=h.MODEL,timings=times,result=result),ensure_ascii=False),flush=True)
finally:
    h.shutdown()
