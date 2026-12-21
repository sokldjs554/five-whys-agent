"""Launch a local CPU server or verify an existing public Space on a real GPU."""
import json
import sys
import os
from gradio_client import Client

public = len(sys.argv) == 2
if not public:
    os.environ["FW_SPACE_CPU"] = "1"
    sys.path.insert(0, "space")
    from app import demo
    demo.queue(max_size=8, default_concurrency_limit=1).launch(
        prevent_thread_lock=True, share=False, server_name="127.0.0.1",server_port=17873,quiet=True)

try:
    client = Client(sys.argv[1] if public else "http://127.0.0.1:17873/",verbose=False)
    questions = json.load(open("../v22/results/cpu.json"))["questions"]
    results = [client.predict(q,api_name="/route") for q in questions]
    for row in results:
        assert row["model_pair_ms"] > 0 and row["device"] and (row["device"]=="CPU") != public
        assert row["selected"] in ("로그 조회","변경 이력","과거 보고서")
    print(json.dumps(results,ensure_ascii=False,indent=2))
finally:
    if not public:
        demo.close()
