import torch, json
from space.router import Router
from pathlib import Path
torch.set_num_threads(3)
engine=Router("cpu")
train=engine.examples
question=[q for a,q in train]

@torch.inference_mode()
def score(prompt, qs):
    chat = [engine.qt.apply_chat_template([dict(role="system",content=prompt),dict(role="user",content=q)], tokenize=False,add_generation_prompt=True) for q in qs]
    x = engine.qt(chat,padding=True,return_tensors="pt")
    out = engine.qwen(**x,logits_to_keep=1,use_cache=False)
    return out.logits[:,-1,engine.ids].tolist()
prompts = [
"각 요청을 아래 3가지 유형으로 분류하고 알파벳 한 글자로만 답하세요.\nA: 로그나 트레이스에서 오류 내용이나 성능 지표를 확인하려는 요청\nB: 버전, 설정, 배포 등 바뀐 사항을 확인하려는 요청\nC: 이전 장애 사례의 원인이나 해결 방법을 확인하려는 요청",
"Classify the user's request. Output only A, B or C.\nA: runtime errors, measurements, traces or log entries\nB: software deployments, releases and configuration changes\nC: lessons learned from past incidents or postmortems",
"将用户的韩语问题分类，只回答 A、B 或 C。\nA 表示查询运行日志、错误信息、请求记录或性能数据。\nB 表示查询配置变更、部署和发布记录。\nC 表示查找过去类似的事故、分析报告和解决经验。"
]

def best(trial):
    return max(trial, key=lambda row: sum(a==pick(v) for (a,_),v in zip(train,row['rows'],strict=True)))


def pick(v):
    return "ABC"[max(range(3),key=v.__getitem__)]


def measure(prompt,texts):
    return [v for i in range(0,len(texts),10) for v in score(prompt,texts[i:i+10])]


if __name__=="__main__":
    from space.router import decide
    import sys
    dev=Path("results/prompts.jsonl")
    if "--screen" in sys.argv:
        with dev.open("w",encoding="utf-8") as f:
            for prompt in prompts:
                print(json.dumps(dict(prompt=prompt,rows=measure(prompt,question)),ensure_ascii=False),file=f)
    trials=[json.loads(s) for s in dev.read_text(encoding="utf-8").splitlines()]
    assert [t["prompt"] for t in trials]==prompts
    winner=best(trials)["prompt"]
    questions=[s.split("\t") for s in Path("challenge.tsv").read_text().splitlines()]
    old={s.split("\t")[-1] for name in ("cases.tsv","fresh.tsv") for s in Path(name).read_text().splitlines()}
    texts=[q for _,q in questions]
    assert len(set(texts)-old)==len(texts)==45
    print(winner,flush=True)
    for rep in range(3):
        results=[]
        values=measure(winner,texts)
        baseline=[r for i in range(0,len(texts),10) for r in engine.score(texts[i:i+10])]
        for i,((label,q),v,r) in enumerate(zip(questions,values,baseline,strict=True),1):
            methods=decide(q,r,0.2)
            methods["description"]=pick(v)
            methods["rule_mini"]=methods["mini"] if methods["rule"]=="-" else methods["rule"]
            results.append(dict(line=i,label=label,description_logits=v,**r,methods=methods))
        Path(f"results/challenge-{rep}.json").write_text(json.dumps(results,ensure_ascii=False)+"\n")
        print(rep,{k:sum(r["label"]==r["methods"][k] for r in results) for k in methods},flush=True)
