"""No credentials or external services required."""
from plans import MENU, Plans


def check():
    now = [0.0]
    cache = Plans(ttl=60, clock=lambda: now[0])
    q = sorted(MENU)[0]
    job = dict(question=q, service="전체 서비스", period="전체 기간")
    payload = dict(messages=[dict(role="user",content=q)], model="synthetic", temperature=0,
                   seed=42, grammar="root ::= [LDR] [0-2] [0-1]")
    plan = dict(payload=payload, question=q)
    result = dict(status="answered", reason="verified", validatedCalls=3, sources=["only-for-test"])
    choice = dict(finish_reason="stop", message={"content":"D10"})
    reply = dict(model="synthetic", choices=[choice], id="do-not-retain")
    key = cache.key(job,plan,"v1")
    assert key and not cache.get(key)
    for field,value in [("question","private"),("service","주문 서비스"),("period","최근 15분"),
                        ("review",True),("refresh",True)]:
        assert not cache.key({**job,field:value}, plan, "v1")
    for updated in [dict(status="failed"),dict(reason="conflict"),dict(validatedCalls=0),dict(sources=[])]:
        assert not cache.remember(key, reply, {**result,**updated})
    for changed in [dict(finish_reason="length"), dict(message={"content":"R31"}),
                    dict(message={"content":"L00 extra"})]:
        assert not cache.remember(key, dict(reply, choices=[dict(choice,**changed)]), result)
    assert not cache.remember(key, dict(reply, model="other"), result)
    assert cache.remember(key, reply, result)
    assert cache.get(key) == ["synthetic","D10"]
    assert "do-not-retain" not in repr(cache.entries) and "only-for-test" not in repr(cache.entries)
    assert cache.get(cache.key(job, plan, "v2")) is None
    for update in [dict(model="other"),dict(grammar="root ::= [LR] [0-1] [0-1]"),
                   dict(messages=[dict(role="system",content="updated"),*payload["messages"]])]:
        assert not cache.get(cache.key(job, dict(plan,payload=dict(payload,**update)), "v1"))
    now[0]=60
    assert cache.get(key) is None and len(cache.entries)==0
    print("Plan cache guard checks passed")


if __name__ == "__main__":
    check()
