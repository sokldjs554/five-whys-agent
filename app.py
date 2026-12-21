"""A bounded Gradio demo, independent of the public incident service."""
import json
import os
from pathlib import Path
import time

CPU = os.getenv("FW_SPACE_CPU") == "1"
if not CPU:
    import spaces

import gradio as gr
import torch
from router import Router, decide

torch.set_num_threads(2)
engine = Router("cpu" if CPU else "cuda")
weight = json.loads(Path(__file__).with_name("frozen.json").read_text())["weight"]
questions = [
    "주문 API 504 오류 로그를 찾아 줘.",
    "최근 주문 배포 내역을 확인해 줘.",
    "이전 커넥션 풀 고갈 보고서를 검색해 줘.",
    "게이트웨이 타임아웃 원본 로그를 보여 줘.",
    "결제 인증이 끊긴 요청의 흐름을 보고 싶어.",
    "주문 이중 청구가 발생한 적이 있다면 그때 어떻게 고쳤어?",
    "추천 결과 정렬 방식을 언제 바꿨는지 알고 싶어.",
]
names = {"A":"로그 조회", "B":"변경 이력", "C":"과거 보고서"}


def probe(question):
    if question not in questions:
        raise ValueError("합성 예시 중 하나를 선택하세요.")
    start = time.perf_counter()
    row = engine.score([question])[0]
    choices = decide(question,row,weight)
    return dict(device="CPU" if CPU else torch.cuda.get_device_name(0),
                qwen=names.get(row["raw"], "형식 오류"),
                qwen_ko=names[choices["korean"]], retrieved=names[choices["mini"]],
                selected=names[choices["routed"]],
                basis="자료 종류 명시" if choices["rule"] != "-" else "한국어 Qwen + MiniLM",
                model_pair_ms=round((time.perf_counter()-start)*1000,2))


if not CPU:
    probe = spaces.GPU(duration=30)(probe)

demo = gr.Interface(
    fn=probe, inputs=gr.Dropdown(choices=questions, value=questions[0], label="장애 질문"),
    outputs=gr.JSON(label="도구 선택 비교"), title="Five Whys AI · 어디부터 확인할까?",
    description=("합성 예시에서 Qwen의 첫 선택과 근거 유형을 반영한 선택을 비교합니다. "
                 "모델을 직접 호출하지만 실제 로그나 운영 DB에는 접근하지 않습니다. "
                 "표시 시간은 할당·대기를 제외한 두 프롬프트와 검색 계산 시간입니다."),
    flagging_mode="never", api_name="route", analytics_enabled=False)
if __name__ == "__main__":
    demo.queue(max_size=8, default_concurrency_limit=1).launch(share=False)
