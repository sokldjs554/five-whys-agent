import argparse
from pathlib import Path
import time
import json
import torch
from space.router import Router, decide


def measure(engine, items, batch=10):
    start = time.perf_counter()
    rows = []
    for first in range(0,len(items),batch):
        sample = items[first:first+batch]
        result = engine.score([q for _,_,q in sample])
        for (i,label,_),r in zip(sample,result,strict=True):
            rows.append(dict(line=i,label=label,**r))
        print(len(rows), round(time.perf_counter()-start,2),flush=True)
    return dict(seconds=round(time.perf_counter()-start,3),rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split",choices=["dev","test"])
    parser.add_argument("--device",default="cpu",choices=["cpu","cuda"])
    args = parser.parse_args()
    torch.set_num_threads(3)
    torch.manual_seed(23)
    cases = [s.split("\t") for s in Path("cases.tsv").read_text(encoding="utf-8").splitlines()]
    items = [(i,a,q) for i,(split,a,q) in enumerate(cases,1) if split==args.split]
    if args.split == "test":
        weight = json.loads(Path("space/frozen.json").read_text())["weight"]
        old = json.loads(Path("../v22/results/cpu.json").read_text())
        items += [(f"old{i}",a,q) for i,(a,q) in enumerate(zip(old["expected"],old["questions"]),1)]
    engine = Router(args.device)
    for n in range(1 if args.split=="dev" else 3):
        result = measure(engine,items)
        result.update(device=args.device,torch=str(torch.__version__),batch=10)
        Path(f"results/{args.split}-{args.device}-{n}.json").write_text(json.dumps(result,ensure_ascii=False)+"\n")
        w = 0.2 if args.split == "dev" else weight
        print({m:sum(decide(cases[r["line"]-1][2],r,w)[m]==r["label"]
              for r in result["rows"] if type(r["line"])==int)
              for m in decide("sample",result["rows"][0],w)},flush=True)
