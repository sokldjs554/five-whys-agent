"""Interactive, loopback-only HTTP benchmark for two model tasks. No external API."""
import json
import os
import platform
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoModel, AutoTokenizer

MODELS = {
    "planner": ("Qwen/Qwen2.5-0.5B-Instruct", "7ae557604adf67be50417f59c2c2f167def9a775"),
    "encoder": ("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"),
}
QUESTIONS = ["주문 API 504 오류 로그를 찾아 줘.", "최근 주문 배포 내역을 확인해 줘.",
             "이전 커넥션 풀 고갈 보고서를 검색해 줘.", "게이트웨이 타임아웃 원본 로그를 보여 줘."]
EXPECTED = ["A", "B", "C", "A"]


def profile(kind, device, path=None):
    name, rev = MODELS[kind]
    start = time.perf_counter()
    dtype = torch.float16 if device == "cuda" else torch.float32
    tok = AutoTokenizer.from_pretrained(path or name, revision=rev)
    cls = AutoModelForCausalLM if kind == "planner" else AutoModel
    model = cls.from_pretrained(path or name, revision=rev, torch_dtype=dtype,
                                use_safetensors=True).eval().to(device)
    if kind == "planner":
        tok.padding_side = "left"
    if device == "cuda":
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
    setup = round(time.perf_counter()-start, 3)

    @torch.inference_mode()
    def run(batch):
        prompts = QUESTIONS[:batch]
        if kind == "planner":
            rule = ("Select the first tool. Answer with a single letter only. "
                    "A = search_logs, B = list_change_events, C = search_past_incidents.")
            prompts = [tok.apply_chat_template([{"role":"system","content":rule},
                        {"role":"user","content":q}], tokenize=False, add_generation_prompt=True) for q in prompts]
        x = tok(prompts, padding=True, truncation=True, max_length=128, return_tensors="pt").to(device)
        if device == "cuda":
            torch.cuda.synchronize()
        start = time.perf_counter()
        if kind == "planner":
            prediction = model.generate(**x, max_new_tokens=1, do_sample=False, pad_token_id=tok.pad_token_id)
        else:
            mask = x.attention_mask.unsqueeze(-1)
            pooled = (model(**x).last_hidden_state.float()*mask).sum(1)/mask.sum(1)
            prediction = torch.nn.functional.normalize(pooled,dim=-1)
        if device == "cuda":
            torch.cuda.synchronize()
        elapsed = time.perf_counter()-start
        if kind == "planner":
            values = [v.strip() for v in tok.batch_decode(prediction[:, -1:],skip_special_tokens=True)]
            meta = dict(output=values, correct=sum(a==b for a,b in zip(values,EXPECTED)),tokens=batch)
        else:
            assert prediction.shape == (batch,384)
            assert torch.allclose(prediction.norm(dim=1),torch.ones(batch,device=device),atol=1e-4)
            meta = dict(dim=384, norms=prediction.norm(dim=1).tolist(),
                        first_similarity=(prediction @ prediction[0]).tolist())
        return dict(inference_ms=round(elapsed*1000,3),**meta)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != "/"+kind or not 0 < int(self.headers.get("Content-Length","0")) <= 64:
                self.send_error(400)
                return
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if req not in ({"batch":1},{"batch":4}):
                self.send_error(400)
                return
            body=json.dumps(run(int(req["batch"])),allow_nan=False).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    rows=[]
    with HTTPServer(("127.0.0.1",0),Handler) as http:
        thread=threading.Thread(target=http.serve_forever,daemon=True)
        thread.start()
        try:
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for size in (1,4):
                for rep in range(4):
                    request=urllib.request.Request("http://127.0.0.1:%s/%s"%(http.server_port,kind),
                        data=json.dumps(dict(batch=size)).encode(),headers={"Content-Type":"application/json"})
                    started=time.perf_counter()
                    with opener.open(request,timeout=120) as response:
                        data=json.load(response)
                    rows.append(dict(batch=size,run=rep,warmup=rep==0,http_ms=round(1000*(time.perf_counter()-started),3),**data))
        finally:
            http.shutdown()
            thread.join()
    return dict(task=kind,model=name,revision=rev,device=device,dtype=str(dtype),load_s=setup,
                peak_allocated_bytes=torch.cuda.max_memory_allocated() if device=="cuda" else None,runs=rows)


def main():
    torch.set_num_threads(2)
    torch.manual_seed(42)
    gpu = torch.cuda.is_available()
    if not gpu and os.getenv("FW_CPU_ONLY") != "1":
        raise RuntimeError("CUDA GPU를 할당한 후 재실행하세요. CPU 결과를 GPU로 기록하지 않습니다.")
    devices = ["cpu"] if not gpu else ["cpu","cuda"]
    data = dict(python=platform.python_version(),torch=str(torch.__version__),transformers=transformers.__version__,
                gpu=torch.cuda.get_device_name(0) if gpu else None,cuda=torch.version.cuda,questions=QUESTIONS,
                expected=EXPECTED,profiles=[])
    for kind in MODELS:
        for device in devices:
            result=profile(kind,device,os.getenv("FW_"+kind.upper()+"_PATH"))
            data["profiles"].append(result)
            times=[r["http_ms"] for r in result["runs"] if not r["warmup"]]
            print(kind,device,"HTTP ms",times,flush=True)
            Path("fivewhys-inference.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    print("Saved fivewhys-inference.json",flush=True)


if __name__ == "__main__":
    main()
