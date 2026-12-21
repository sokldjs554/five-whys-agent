"""Bounded synthetic inputs and public checkpoints only."""
import os
import time

CPU = os.getenv("FW_SPACE_CPU") == "1"
if not CPU:
    import spaces

import gradio as gr
import torch
from transformers import AutoModel, AutoModelForCausalLM, AutoTokenizer


device = "cpu" if CPU else "cuda"
dtype = torch.float32 if CPU else torch.float16
torch.set_num_threads(2)
questions = [
    "주문 API 504 오류 로그를 찾아 줘.",
    "최근 주문 배포 내역을 확인해 줘.",
    "이전 커넥션 풀 고갈 보고서를 검색해 줘.",
    "게이트웨이 타임아웃 원본 로그를 보여 줘.",
]
expected = ["A","B","C","A"]


def load(name, revision, kind):
    tokenizer = AutoTokenizer.from_pretrained(name,revision=revision)
    model = kind.from_pretrained(name,revision=revision,use_safetensors=True,torch_dtype=dtype)
    return tokenizer, model.eval().to(device)


qt, qwen = load(os.getenv("FW_PLANNER_PATH") or "Qwen/Qwen2.5-0.5B-Instruct",
                "7ae557604adf67be50417f59c2c2f167def9a775", AutoModelForCausalLM)
mt, mini = load(os.getenv("FW_ENCODER_PATH") or "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
                "e8f8c211226b894fcb81acc59f3b34ba3efd5f42", AutoModel)


@torch.inference_mode()
def run(question):
    i = questions.index(question)
    text = questions[i]
    if not CPU:
        torch.cuda.synchronize()
    start = time.perf_counter()
    rule = ("Select the first tool. Answer with a single letter only. "
            "A = search_logs, B = list_change_events, C = search_past_incidents.")
    prompt = qt.apply_chat_template([{"role":"system","content":rule},{"role":"user","content":text}],
                                    tokenize=False, add_generation_prompt=True)
    x = qt([prompt],return_tensors="pt").to(device)
    token = qwen.generate(**x, max_new_tokens=1,do_sample=False,pad_token_id=qt.pad_token_id)
    choice = qt.decode(token[0,-1:],skip_special_tokens=True).strip()
    mid = time.perf_counter()
    x = mt([text],return_tensors="pt").to(device)
    mask = x.attention_mask.unsqueeze(-1)
    pooled = (mini(**x).last_hidden_state.float()*mask).sum(1)/mask.sum(1)
    vec = torch.nn.functional.normalize(pooled,dim=-1)
    norm = vec.norm().item()
    end = time.perf_counter()
    return dict(device="cpu" if CPU else torch.cuda.get_device_name(0),dtype=str(dtype),
                tool=choice,expected=expected[i],match=choice==expected[i],dimension=vec.shape[1],
                norm=norm,planner_ms=round(1000*(mid-start),3),encoder_ms=round(1000*(end-mid),3))


if not CPU:
    run = spaces.GPU(duration=30)(run)

demo = gr.Interface(fn=run,inputs=gr.Dropdown(questions,value=questions[0],label="합성 질문"),
                    outputs=gr.JSON(label="도구 선택과 임베딩"),title="Five Whys · Qwen + MiniLM",
                    description="A 로그 · B 배포 · C 과거 보고서. 도구 선택과 벡터 계산만 수행합니다. 대기 시간은 제외합니다.",
                    flagging_mode="never",api_name="probe",analytics_enabled=False)
if __name__ == "__main__":
    demo.queue(max_size=8,default_concurrency_limit=1).launch(share=False)
