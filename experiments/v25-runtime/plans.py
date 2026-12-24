"""Process-local planner cache for the public V25 tool menu, single worker slot."""
import json
import re
import time
from collections import OrderedDict

# Only templates emitted by V25's plan25. Never admit arbitrary user input.
MENU = frozenset(
    f"주문 서비스 {term} 장애 원인 조사 · 배포 이력과 로그"
    for term in ("게이트웨이 504", "HikariPool", "customer_ref slow query")
)


class Plans:
    def __init__(self, ttl=300, clock=time.monotonic):
        self.entries = OrderedDict()
        self.ttl, self.clock = ttl, clock

    def key(self, job, plan, revision):
        if (not plan or not revision or job.get("review") or job.get("refresh")
                or job.get("question") not in MENU or job["question"] != plan["question"]
                or job.get("service") != "전체 서비스" or job.get("period") != "전체 기간"):
            return None
        data = plan["payload"]
        if (data.get("temperature") != 0 or data.get("seed") != 42 or
                data["messages"][-1]["content"] != job["question"]):
            return None
        return (revision, json.dumps(plan, sort_keys=True, ensure_ascii=False))

    def get(self, key):
        if key not in self.entries:
            return None
        limit, stored = self.entries[key]
        if self.clock() >= limit:
            del self.entries[key]
            return None
        self.entries.move_to_end(key)
        return json.loads(stored)

    def remember(self, key, completion, result):
        if (key is None or result.get("status") != "answered" or result.get("reason") != "verified"
                or not result.get("sources") or result.get("validatedCalls", 0) < 1):
            return False
        plan = json.loads(key[1])
        choice = completion["choices"][0]
        code = choice["message"]["content"].strip()
        grammar = plan["payload"]["grammar"].split("::= ")[1].replace(" ", "")
        if (choice["finish_reason"] != "stop" or completion["model"] != plan["payload"]["model"]
                or not re.fullmatch(r"[LDR][0-9][0-9]", code) or not re.fullmatch(grammar, code)):
            return False
        # Only retain the verified three-character decision and its model ID.
        self.entries[key] = (self.clock()+self.ttl, json.dumps([completion["model"], code]))
        while len(self.entries) > len(MENU):
            self.entries.popitem(last=False)
        return True
