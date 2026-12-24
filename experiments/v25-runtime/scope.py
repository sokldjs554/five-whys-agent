"""Collapse only identical repetitions. Fail on absent or inconsistent scores."""
import json
import sys
from pathlib import Path

sizes = {"challenge":12,"fresh":20,"cases":30,"unseen":12,"probe":10}


def compact(folder, dataset, mode):
    source = [json.loads((folder/f"{dataset}-{mode}-{r}.json").read_text()) for r in (1,2,3)]
    assert source[0] == source[1] == source[2]
    assert len(source[0]) == sizes[dataset]
    return [[r["case"],r["kind"],r["pass"],r["valid"],r["status"],r["partial"],r["calls"],r["keys"]] for r in source[0]]


def report(scores):
    for name,group in scores.items():
        dataset = name.split("-")[0]
        assert [r[0] for r in group] == list(range(1,sizes[dataset]+1))
        assert all(r[3] for r in group)
        print(name, "passed",sum(r[2] for r in group),"/",len(group),"failed",
              [r[0] for r in group if not r[2]],"calls",sum(r[6] for r in group))


if __name__ == "__main__":
    if len(sys.argv)>1:
        root = Path(sys.argv[1])
        data = {ds+"-revised":compact(root,ds,"revised") for ds in sizes}
        data["challenge-original"] = compact(root,"challenge","original")
        if len(sys.argv)>2:
            reference = Path(sys.argv[2])
            data["fresh-original"] = compact(reference,"fresh","base")
        (root/"scope.json").write_text(json.dumps(data,ensure_ascii=False)+"\n")
    else:
        data = json.loads(Path(__file__).with_name("scope.json").read_text())
        assert len(data) == 7
        for ds in ("challenge","fresh"):
            assert [r[1] for r in data[ds+"-original"]] == [r[1] for r in data[ds+"-revised"]]
    report(data)
