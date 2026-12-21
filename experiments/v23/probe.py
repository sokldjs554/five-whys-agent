"""An independent follow-up. Fit a small readout on Qwen features from dev only."""
import json
from pathlib import Path
import torch
from space.router import Router, decide, LABELS

torch.set_num_threads(3)
torch.manual_seed(23)
engine=Router("cpu")
train=[s.split("\t") for s in Path("space/examples.tsv").read_text().splitlines()]
test=[s.split("\t") for s in Path("fresh.tsv").read_text().splitlines()]
assert all(len(t)==2 for t in train+test)
prior={s.split("\t")[-1] for s in Path("cases.tsv").read_text().splitlines()}
assert not any(q in prior for _,q in test)


@torch.inference_mode()
def features(rows):
    vectors=[]
    for i in range(0,len(rows),10):
        x=engine.qt([q for _,q in rows[i:i+10]],return_tensors="pt",padding=True)
        out=engine.qwen.model(**x,use_cache=False,output_hidden_states=True)
        mask=x.attention_mask.unsqueeze(-1)
        v=torch.cat([(out.hidden_states[k]*mask).sum(1)/mask.sum(1) for k in (12,20)],dim=1)
        vectors.append(v)
    return torch.cat(vectors)


def unit(x):
    return torch.nn.functional.normalize(x,dim=1)


base=features(train)
mu=base.mean(0)
x=unit(base-mu)
y=torch.tensor([[float(a==k) for k in LABELS] for a,_ in train])
coef=x.T @ torch.linalg.solve(x@x.T+0.1*torch.eye(len(x)),y)
for rep in range(3):
    preds=(unit(features(test)-mu)@coef).tolist()
    scores=[]
    for i in range(0,len(test),10):
        scores.extend(engine.score([q for _,q in test[i:i+10]]))
    rows=[]
    for i,((label,q),v,r) in enumerate(zip(test,preds,scores,strict=True)):
        dec=decide(q,r,0.2)
        probe=LABELS[max(range(3),key=v.__getitem__)]
        rows.append(dict(line=i+1,label=label,readout=v,**r,methods=dict(**dec,probe=probe,
                    rule_probe=probe if dec["rule"]=="-" else dec["rule"],
                    rule_mini=dec["mini"] if dec["rule"]=="-" else dec["rule"])))
    Path(f"results/fresh-{rep}.json").write_text(json.dumps(rows,ensure_ascii=False)+"\n")
    print(rep,{k:sum(r["label"]==r["methods"][k] for r in rows) for k in rows[0]["methods"]},flush=True)
