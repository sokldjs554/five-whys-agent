"""CPU exploratory set only. Do not tune on the Loghub evaluation or participant data."""
import os
import json
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from inference import QUESTIONS, EXPECTED, MODELS

torch.set_num_threads(2)
name, rev = MODELS["planner"]
source = os.getenv("FW_PLANNER_PATH") or name
tok = AutoTokenizer.from_pretrained(source,padding_side="left",revision=rev)
model = AutoModelForCausalLM.from_pretrained(source,use_safetensors=True,revision=rev).eval()
questions = QUESTIONS+["결제 서버 오류 메시지를 확인해 주세요","인증 서버 변경 기록을 추적해 줘",
                       "배송 서비스에서 비슷한 문제가 예전에도 있었어?","어제 원인 분석 문서는?",
                       "지난 릴리스에서 무엇이 바뀌었어?","서버 로그를 열어 봐"]
expected = EXPECTED+list("ABCCBA")
examples = [("앱 배포 목록","B"),("이전 장애 사례 조회","C"),("서버 에러 로그 확인","A")]
rules = [
    "Select the first tool. Answer with a single letter only. A = search_logs, B = list_change_events, C = search_past_incidents.",
    """요청을 분류하고 알파벳 하나만 출력하세요.
A 로그 조회
B 배포 이력 확인
C 과거 장애 보고서 검색
예시
서버 에러 로그 확인 → A
앱 배포 목록 → B
이전 장애 사례 조회 → C""",
    "Classify the request as A (장애 로그, 오류 메시지), B (변경 사항, 배포), or C (과거 유사 장애, 보고서). Respond with A, B or C.",
]


def chat(rule, q, pairs):
    turns = [dict(role="system",content=rule)]
    for a,b in pairs:
        turns.extend([dict(role="user",content=a),dict(role="assistant",content=b)])
    return tok.apply_chat_template(turns+[dict(role="user",content=q)],tokenize=False,add_generation_prompt=True)


@torch.inference_mode()
def trial(prompts, constrained=False):
    x = tok(prompts,padding=True,return_tensors="pt")
    logits = model(**x,logits_to_keep=1).logits[:,-1,:]
    raw = tok.batch_decode(logits.argmax(1)[:,None])
    pred = raw
    if constrained:
        ids = [tok.encode(a,add_special_tokens=False)[0] for a in [" 로그"," 배포"," 보고서"]]
        assert len(set(ids)) == 3
        pred = ["ABC"[i] for i in logits[:,ids].argmax(1)]
    return dict(raw=raw,output=pred,correct=sum(a==b for a,b in zip(pred,expected)))


if __name__ == "__main__":
    prefix = """질문에 필요한 자료를 로그, 배포, 보고서 중 하나로 분류합니다.
질문: 앱 배포 목록
자료: 배포
질문: 이전 장애 사례 조회
자료: 보고서
질문: 서버 에러 로그 확인
자료: 로그
질문: """
    results = [trial([chat(rule,q,examples if i==2 else []) for q in questions]) for i,rule in enumerate(rules)]
    results.append(trial([prefix+q+"\n자료:" for q in questions],True))
    print([row["correct"] for row in results])
    Path("results/routing.json").write_text(json.dumps(dict(questions=questions,expected=expected,
        trials=results),ensure_ascii=False,indent=2)+"\n")
