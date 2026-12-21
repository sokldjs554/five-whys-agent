"""Aggregate anonymous paired ratings. Reads private files locally, exports counts only."""
from collections import Counter
from math import comb
import argparse
import csv
import json


def compare(counts):
    up = down = same = before = after = 0
    for (a,b),n in counts.items():
        if not (1 <= a <= 5 and 1 <= b <= 5 and type(n) is int and n >= 0):
            raise ValueError("invalid score or frequency")
        before += a*n
        after += b*n
        up += n*(a<b)
        same += n*(a==b)
        down += n*(a>b)
    total=up+same+down
    if not total:
        return dict(pairs=0,before=None,after=None,delta=None)
    m=up+down
    p=min(1,2*sum(comb(m,i) for i in range(min(up,down)+1))/(2**m)) if m else None
    return dict(pairs=total,before=before/total,after=after/total,delta=(after-before)/total,
                increased=up,unchanged=same,decreased=down,two_sided_sign_p=p)


def matched(rows):
    """A pair ID is issued only after consent and a verified same-question match."""
    seen=set()
    counts=Counter()
    for row in rows:
        if set(row)!={"pair","before","after"}:
            raise ValueError("use only pair,before,after")
        code=row["pair"].strip()
        if not code or code in seen:
            raise ValueError("missing or duplicate anonymous match")
        seen.add(code)
        counts[int(row["before"]),int(row["after"])]+=1
    return compare(counts)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--local-csv")
    opts=parser.parse_args()
    if opts.local_csv:
        with open(opts.local_csv,encoding="utf-8-sig",newline="") as f:
            report=matched(csv.DictReader(f))
    else:
        report=compare({(1,5):2,(3,4):2,(3,5):1,(4,4):5})
    print(json.dumps(report,indent=2))
