"""Hugging Face Gradio ZeroGPU. Only the model's three-token plan runs on GPU."""
import asyncio
import hashlib
import io
import os
from pathlib import Path
import re
import sys
import tarfile
import tempfile
import threading
import time
from urllib.request import urlopen
import uuid

CPU = os.getenv("FW_LOCAL_CPU_TEST") == "1" and not os.getenv("SPACE_ID")
if not CPU:
    import spaces
import torch
import gradio as gr
from transformers import AutoTokenizer, AutoModelForCausalLM

REV = "11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb"
MANIFEST = "c34bb1bc765d767a8eadb3c7610f3add26398c3b0fa426d7acfb07b1cc4e3cfe"
MODEL = "qwen2.5-0.5b-instruct"
WEIGHTS = "7ae557604adf67be50417f59c2c2f167def9a775"
MENU = {
  "gateway": "주문 서비스 게이트웨이 504 장애 원인 조사 · 배포 이력과 로그",
  "pool": "주문 서비스 HikariPool 장애 원인 조사 · 배포 이력과 로그",
  "sql": "주문 서비스 customer_ref slow query 장애 원인 조사 · 배포 이력과 로그",
  "demo0": "주문 서비스 게이트웨이 장애 원인 조사 · 주문 서비스에서 504 오류가 발생한 이유가 뭐야?",
  "demo1": "주문 서비스  장애 원인 조사 · 최근 배포가 주문 서비스 장애에 영향을 미쳤어?",
  "demo2": "주문 서비스  장애 원인 조사 · 이전에도 주문 서비스에 비슷한 장애가 있었어?",
  "demo3": "커넥션 풀 고갈 보고서와 캐시 스탬피드 보고서의 근본 원인을 비교해 줘."
}


def load_agent():
    # Verify the public synthetic scenario and agent sources before importing.
    folder = tempfile.TemporaryDirectory()
    dest = Path(folder.name)
    url = "https://codeload.github.com/sokldjs554/five-whys-agent/tar.gz/" + REV
    with urlopen(url, timeout=50) as stream:
        archive = stream.read(48 * 1024 * 1024)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        def read(name, digest):
            item = tar.getmember("five-whys-agent-" + REV + "/" + name)
            if not item.isfile() or item.size > 8 * 1024 * 1024:
                raise ValueError("Bad entry")
            data = tar.extractfile(item).read()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("Agent source mismatch")
            return data
        for line in read("deploy/v21/SHA256SUMS", MANIFEST).decode().splitlines():
            digest, name = line.split(maxsplit=1)
            if name.startswith(("src/fivewhys/", "deploy/v20.1/backend/", "deploy/v21/backend/")) or name == "desk-demo/runs.json":
                path = dest / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(read(name, digest))
    sys.path[:0] = [str(dest / "deploy/v21"), str(dest / "src")]
    return folder


os.environ["RENDER_GIT_COMMIT"] = REV
agent_folder = load_agent()
from backend.phase import prepare, resolve

torch.set_num_threads(2)
device = "cpu" if CPU else "cuda"
source = os.getenv("FW_WEIGHTS") if CPU else "Qwen/Qwen2.5-0.5B-Instruct"
tokenizer = AutoTokenizer.from_pretrained(source, revision=WEIGHTS)
model = AutoModelForCausalLM.from_pretrained(
    source, revision=WEIGHTS, torch_dtype=torch.float32 if CPU else torch.float16,
    use_safetensors=True,
).eval().to(device)
lock = threading.Lock()


def infer(payload):
    started = time.perf_counter()
    ids = tokenizer.apply_chat_template(payload["messages"], add_generation_prompt=True,
                                        return_tensors="pt").to(device)
    length = ids.shape[1]
    # Select one token from each grammar class with greedy constrained decoding.
    output = ""
    with torch.inference_mode():
        for cls in re.findall(r"\[[^\]]+\]", payload["grammar"]):
            alphabet = [c for c in "LDR0123" if re.fullmatch(cls,c)]
            tokens = [tokenizer.encode(c, add_special_tokens=False) for c in alphabet]
            if not tokens or any(len(t) != 1 for t in tokens):
                raise ValueError("Unsupported planner grammar")
            allowed = [t[0] for t in tokens]
            logits = model(input_ids=ids, use_cache=False, logits_to_keep=1).logits[0,-1]
            index = logits[allowed].argmax().item()
            output += alphabet[index]
            ids = torch.cat([ids, ids.new_tensor([[allowed[index]]])], dim=1)
    elapsed = round(1000*(time.perf_counter()-started), 2)
    completion = dict(model=MODEL, id=uuid.uuid4().hex,
        choices=[dict(finish_reason="stop", message=dict(content=output))],
        usage=dict(prompt_tokens=length, completion_tokens=len(output)))
    return dict(completion=completion, elapsed=elapsed), ("CPU" if CPU else torch.cuda.get_device_name(0))


if not CPU:
    infer = spaces.GPU(duration=10)(infer)


def investigate(code):
    if not isinstance(code,str) or code not in MENU:
        raise gr.Error("목록에 있는 예제를 선택해 주세요.")
    with lock:
        job = dict(question=MENU[code], service="전체 서비스", period="전체 기간")
        plan = prepare(job, MODEL)
        if not plan:
            raise gr.Error("조사 범위 확인 실패")
        answer, hardware = infer(plan["payload"])
        timings = dict(inferenceMs=answer["elapsed"], searchMs=0, verifyMs=0)
        result = asyncio.run(resolve(dict(request=plan, response=answer, model=MODEL, input=job), timings))
        if result.get("reason") != "verified" or not result.get("sources") or result.get("modelCalls") != 1:
            raise gr.Error("근거 검증 실패")
        for step in result["steps"]:
            usage = step.get("data",{}).get("model_usage")
            if usage:
                usage.update(backend="transformers", device=hardware)
                usage.pop("request_id",None)
        result.update(modelVersion=MODEL,runnerVersion="V21 Gradio",timings=timings)
        return dict(route=code, result=result, device=hardware, revision=WEIGHTS)


demo = gr.Interface(fn=investigate,
    inputs=gr.Dropdown(choices=[(label,code) for code,label in MENU.items()],
                       value="gateway", label="조사할 예제"),
    outputs=gr.JSON(label="조사 결과와 인용 근거"),
    title="Five Whys AI · 주문 장애 조사",
    description="Qwen으로 조사 계획을 세우고 MCP로 합성 로그와 보고서를 확인합니다. 운영 DB와 연결되지 않습니다.",
    flagging_mode="never", analytics_enabled=False, api_name="investigate")
if __name__ == "__main__":
    demo.queue(max_size=6, default_concurrency_limit=1).launch(share=False)
