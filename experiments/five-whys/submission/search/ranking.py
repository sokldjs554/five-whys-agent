"""Rerank already validated rows within an explicit incident scope."""
from dataclasses import dataclass
from datetime import datetime
@dataclass(frozen=True)
class Scope:
    service: str
    since: datetime
    start: datetime
    end: datetime
    def __post_init__(self):
        if not (self.service and self.since <= self.start < self.end and
                all(t.utcoffset() is not None for t in (self.since,self.start,self.end))):
            raise ValueError("invalid incident scope")

def rank_events(rows, scope, *, changes, matches, strict=True):
    selected = []
    for item in rows:
        t = datetime.fromisoformat(item['ts'])
        if t.utcoffset() is None:
            raise ValueError("ambiguous time")
        if changes:
            ok = (item['service']==scope.service and item['kind']=='deploy'
                  and scope.since<=t<=scope.start)
        else:
            ok = scope.start<=t<scope.end and bool(matches(item))
        if ok or not strict:
            selected.append(((not ok,not changes and item['level'] not in ('ERROR','FATAL'),-t.timestamp()),item))
    return [item for key,item in sorted(selected,key=lambda x:x[0])]
