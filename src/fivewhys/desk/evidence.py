"""Check agreement and generate statements directly from the retrieved records."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta

from fivewhys.desk.mcp_tools import DeskError
from fivewhys.scenarios.generator import BASE_TIME, BASELINE_MINUTES, INCIDENT_MINUTES

WINDOW_START = BASE_TIME + timedelta(minutes=BASELINE_MINUTES)
WINDOW_END = WINDOW_START + timedelta(minutes=INCIDENT_MINUTES)
# Route familiar diagnosis requests by subject and intent. Explicitly exclude other
# operational questions whose requested fact cannot be established from these sources.
_SUBJECT = re.compile(
    r"주문|오더|orders?\b|order-service|hikari|커넥션|연결\s*풀|connection\s*pool|"
    r"db\s*(pool|풀)|customer_ref|db_pool_exhaustion", re.I)
_INTENT = re.compile(
    r"장애|근거|증거|원인|배포|비교|문서|로그|타임아웃|고갈|이력|변경|유사|오류|왜|실패|지연|느려|느린|느리|"
    r"진단|조사|분석|문제|무슨\s*일|incident|cause|evidence|deploy|change|timeout|timed out|"
    r"exhaust|logs?\b|diagnos|compar|postmortem|why|fail|investigat|went wrong", re.I)
_UNSUPPORTED = re.compile(
    r"매출|손실|금액|비용|급여|고객\s*수|사용자\s*수|몇\s*(건|명|퍼센트)|오류율|장애율|"
    r"날씨|개인정보|비밀번호|연락처|담당자|이메일|리전|지역|복구|복원|해결\s*시간|"
    r"인증서|쿠버네티스|메모리|디스크|캐시|결제|스탬피드|디엔에스|[\u3400-\u9fff]|"
    r"revenue|loss|how (many|much)|error rate|percent|password|credential|email|weather|"
    r"region|country|recover|restor|resolution time|duration|issuer|certificate|kubernetes|"
    r"\b(?:k8s|dns|tls|redis|kafka|oom|cache|payment|disk|memory)\b", re.I)
# An order-related operation can belong to another investigation target. Match
# explicit systems or a target with its own symptom, not a bare mention: an
# alert about order API latency is still an order API investigation.
_UNSUPPORTED_TARGET = re.compile(
    r"(?:알림|배송)\s*(?:서비스|API|시스템|서버|모듈)|"
    r"추천\s*(?:모델|엔진|시스템|서비스|API)|"
    r"(?:느려진|느린|지연된|늦은|실패한)\s*(?:주문|오더)(?:\s*(?:완료|서비스))?\s*(?:알림|배송)|"
    r"(?:알림|배송|추천)(?:은|는|이|가|을|를|도|만|의|에서)?\s*"
    r"(?:(?:응답|처리|전송|발송|속도)(?:은|는|이|가|을|를|도|만|의)?\s*){0,2}(?:왜\s*)?"
    r"(?:지연|느려|느린|느리|늦|장애|오류|실패|타임아웃|고갈|원인|조사|분석|진단)|"
    r"\b(?:delayed|slow|failed)\s+orders?\s+(?:notifications?|shipping|deliver(?:y|ies))\b|"
    r"\b(?:notifications?|deliver(?:y|ies)|shipping|recommendations?)\b"
    r"(?:[-_\s]+(?:service|api|system|server|model|engine)\b|"
    r"[-_\s]+(?:(?:response|processing|dispatch|is|are)\s+){0,2}"
    r"(?:latency|delays?|delayed|slow|timeouts?|failures?|errors?)\b)", re.I)
_MULTI_REPORT = re.compile(
    r"(?:여러|각각|양쪽|두|세|모든|전체|복수|[2-9])\s*(?:개의?\s*)?(?:장애\s*)?(?:문서|사례|보고서)|"
    r"(?:문서|사례|보고서)\s*(?:두|세|[2-9]|각각)|"
    r"\b(?:both|two|multiple|all|each)\s+(?:(?:historical|past|incident)\s+)*(?:reports?|documents?|postmortems?|cases?)",
    re.I)
_SERVICE = re.compile(
    r"(?<![a-z0-9_-])[a-z0-9]+(?:-[a-z0-9]+)*-service(?![a-z0-9_-])",
    re.I | re.ASCII,
)
_KOREAN_SERVICE = re.compile(
    r"(?<![\w-])([가-힣][가-힣0-9_-]*)"
    r"(?:[ \t]*서비스|"
    r"(?:[ \t]+(?:조회|생성|검색|등록|수정|삭제)"
    r"(?:/(?:조회|생성|검색|등록|수정|삭제))*)?[ \t]*API)"
    r"(?![A-Za-z0-9_-])",
    re.I,
)
_SERVICE_REFERENCES = {"해당", "이", "그", "본", "같은", "동일", "이후", "이전", "당시"}
_SERVICE_TARGET = re.compile(r"서비스|(?<![a-z0-9_])(?:api|service)(?![a-z0-9_])", re.I)
_HTTP_504 = re.compile(r"(?<![A-Za-z0-9_.])504(?![A-Za-z0-9_]|\.\d)")
_REQUEST_IDENTIFIER = re.compile(
    r"(?:\b(?:request|req)[ _-]*(?:id|number|no)\b"
    r"|요청\s*(?:번호|식별자|아이디|id)"
    r"|요청(?=\s*[:=#]?\s*\d))"
    r"""["']?\s*[:=#]?\s*["']?(?P<value>[a-z0-9][a-z0-9_.:-]*)""",
    re.I,
)
_HTTP_504_PREFIX = re.compile(
    r"(?:\bhttp(?:/\d+(?:\.\d+)*)?\s+|\bresponding\s+|"
    r"""\b(?:http[_ -]?)?status(?:[_ -]?code)?["']?\s*[:=]\s*["']?\s*|"""
    r"(?:오류|에러|응답|상태)\s*(?:코드)?\s*[:=]?\s*)$",
    re.I,
)
_HTTP_504_SUFFIX = re.compile(
    r"^\s*(?:gateway\s+timeout\b|error\b|timeout\b|오류|에러|타임아웃)",
    re.I,
)
_VERSION = re.compile(r"v\d+\.\d+(?:\.\d+)?", re.I)


def unsupported_current_subject(question: str) -> bool:
    return bool(_UNSUPPORTED.search(question) or _UNSUPPORTED_TARGET.search(question)
                or mentions_other_service(question))


def in_scope(question: str) -> bool:
    if not isinstance(question, str) or not 0 < len(question.strip()) <= 800:
        return False
    subject = bool(_SUBJECT.search(question))
    is_504 = has_504_code(question)
    intent = bool(_INTENT.search(question) or is_504
                  or subject and _REQUEST_IDENTIFIER.search(question))
    return bool(
        (subject or is_504) and intent
        and not unsupported_current_subject(question) and not _MULTI_REPORT.search(question)
    )


# The reporter (gateway) and the downstream service (orders) play different
# roles. Only bind the log source when the question identifies both and describes
# a wait that expired; a general mention of a proxy is not that observation.
_GATEWAY_KO = re.compile(r"게이트\s*웨이|프록시|관문|앞단|중계(?:기|\s*서버)")
_ORDER_TARGET = re.compile(r"주문|오더|order-service", re.I)
_EXPIRED_WAIT = re.compile(
    r"타임\s*아웃|시간.{0,5}(?:초과|만료)|(?:기한|제한\s*시간|대기\s*시간).{0,18}(?:지나|지난|지났|넘|안\s*왔|못)|"
    r"(?:제때|제시간).{0,12}(?:못|않|없)|기다리.{0,16}(?:끊|종료|포기)|응답\s*지연"
)


def order_gateway_source(question: str) -> bool:
    return bool(_GATEWAY_KO.search(question) and _ORDER_TARGET.search(question))


def korean_gateway_timeout(question: str) -> bool:
    return bool(order_gateway_source(question) and _EXPIRED_WAIT.search(question))


# Resolve the two parties when an intermediary reports a missing reply. The
# upstream role is a search key. The record must establish the cause.
_MISSING_REPLY = re.compile(
    r"(?:응답|회신|답)(?:을|를|이|가|은|는|도)?\s*"
    r"(?:못\s*받|받지\s*못|(?:돌아)?오지\s*않|안\s*(?:돌아)?(?:오|왔))"
)


def missing_gateway_reply(question: str) -> bool:
    return bool(order_gateway_source(question) and _MISSING_REPLY.search(question))


def has_504_code(question: str) -> bool:
    """Require status context and exclude numeric occurrences inside request IDs."""
    identifiers = [match.span("value") for match in _REQUEST_IDENTIFIER.finditer(question)]
    for match in _HTTP_504.finditer(question):
        if any(start <= match.start() < end for start, end in identifiers):
            continue
        if (_HTTP_504_PREFIX.search(question[:match.start()])
                or _HTTP_504_SUFFIX.match(question[match.end():])):
            return True
    return False


def current_log_query(question):
    lower = question.lower()
    is_504 = has_504_code(question)
    log_args = {"query": "HikariPool Connection is not available timed out", "service": "order-service"}
    if missing_gateway_reply(question) and not is_504 and not korean_gateway_timeout(question):
        log_args = {"query": "upstream", "service": "api-gateway"}
    elif is_504 or "게이트웨이" in lower or "gateway" in lower or korean_gateway_timeout(question):
        log_args = {"query": "Upstream timeout responding 504", "service": "api-gateway"}
    elif "customer_ref" in lower or "슬로우" in lower or "slow query" in lower:
        log_args = {"query": "slow query customer_ref", "service": "mysql"}
    return {**log_args, "limit": 5}


def timestamp(row):
    try:
        ts = datetime.fromisoformat(row["ts"])
        if ts.utcoffset() is None:
            raise ValueError("timezone required")
        return ts
    except ValueError as error:
        raise DeskError("invalid_result") from error


def unique_records(rows, key):
    records = {}
    for row in rows:
        identity = key(row)
        if identity in records and records[identity] != row:
            raise DeskError("conflict")
        records[identity] = row
    return list(records.values())


def log_observation(row) -> str | None:
    service, msg = row["service"], row["message"].lower()
    if row["level"] not in {"WARN", "ERROR", "FATAL"} or not WINDOW_START <= timestamp(row) <= WINDOW_END:
        return None
    if service == "order-service" and "hikaripool" in msg:
        if "not available" in msg and "timed out" in msg:
            return "주문 서비스가 DB 커넥션을 얻지 못해 요청이 타임아웃됐습니다."
        if "acquisition time" in msg and "exceeds" in msg:
            return "주문 서비스의 DB 커넥션 획득 시간이 경고 기준을 넘었습니다."
    if service == "order-service" and "sqltransientconnectionexception" in msg:
        return "주문 조회가 DB 연결 예외로 실패했습니다."
    if service == "mysql" and "slow query" in msg and "customer_ref" in msg:
        return "MySQL이 customer_ref 조건의 주문 조회를 슬로우 쿼리로 기록했습니다."
    if (
        service == "api-gateway"
        and re.search(r"(?<![\w-])order-service(?![\w-])", msg)
        and "timeout" in msg
        and has_504_code(msg)
    ):
        return "게이트웨이가 주문 서비스의 응답을 기다리다가 504를 반환했습니다."
    return None


_POOL = re.compile(r"hikaripool|connection pool|커넥션\s*풀|연결\s*풀", re.I)
_POOL_FAILURE = re.compile(
    r"(?:pool|풀)(?:이|이\s*|은|을|가|은\s*)?\s*(?:고갈|exhaust|was exhausted|is exhausted)|"
    r"exhaust(?:ed|ion of)\s+(?:the\s+)?(?:connection\s+)?pool|"
    r"connection is not available|커넥션을 얻지 못", re.I)
_QUERY_FAILURE = re.compile(r"풀스캔|full scan|slow query|슬로우\s*쿼리|인덱스\s*없|비인덱스", re.I)
_NEGATED = re.compile(
    r"(?:고갈|타임아웃)(?:이|은|되지|되지도)?\s*(?:않|없|아니)|"
    r"(?:no|not|never)\s+(?:pool\s+)?(?:exhaust|timed out)|ruled out", re.I)


def mentioned_services(sentence: str) -> set[str]:
    """Normalize named service/API targets; leave references for the caller's context."""
    names = {name.lower() for name in _SERVICE.findall(sentence)}
    for name in _KOREAN_SERVICE.findall(sentence):
        if name in _SERVICE_REFERENCES:
            continue
        names.add("order-service" if name in {"주문", "오더"} else f"ko:{name}")
    return names


def mentions_other_service(sentence: str) -> bool:
    return any(name != "order-service" for name in mentioned_services(sentence))


def historical_quote(doc, log, deployment):
    # Check the text itself for both an overlapping entity and a failure mechanism.
    # Returned filenames, headings and number of retrieved chunks confer no support.
    text = doc["text"].removeprefix(doc["section"] + "\n")
    current = log["message"].lower()
    # None: no target stated yet; empty set: a target was mentioned but unresolved.
    service_context = None
    order_subject = False
    shares_pool = "hikaripool" in current or "sqltransientconnectionexception" in current
    shares_query = "customer_ref" in deployment["description"].lower()
    for sentence in re.split(r"(?<=[.!?])\s+|\n(?=[-*0-9])", text):
        names = mentioned_services(sentence)
        if names:
            service_context = names
            order_subject = names == {"order-service"}
        elif service_context is None and _SERVICE_TARGET.search(sentence):
            service_context = set()
        if (_NEGATED.search(sentence)
                or service_context is not None and service_context != {"order-service"}):
            continue
        if shares_query and "customer_ref" in sentence.lower() and _QUERY_FAILURE.search(sentence):
            return sentence.strip()
        if (shares_pool or order_subject) and _POOL.search(sentence) and _POOL_FAILURE.search(sentence):
            return sentence.strip()
    return None


def current_evidence(data, question):
    changes = unique_records(data["list_change_events"], lambda r: r["id"])
    logs = unique_records(data["search_logs"], lambda r: r["id"])
    deployments = [
        row for row in changes
        if row["service"] == "order-service" and row["kind"] == "deploy"
        and BASE_TIME <= timestamp(row) <= WINDOW_START
    ]
    if len(deployments) > 1:
        raise DeskError("conflict")
    deployment = next((r for r in deployments if "customer_ref" in r["description"]), None)
    # Even when the symptom could not be normalized for planning, evidence
    # from another service cannot establish what the named intermediary saw.
    if order_gateway_source(question) or has_504_code(question):
        logs = [r for r in logs if r["service"] == "api-gateway"]
    match = next(((r, msg) for r in logs if (msg := log_observation(r))), None)
    if not (deployment and match):
        raise DeskError("insufficient_evidence")
    requested_versions = {v.lower() for v in _VERSION.findall(question)}
    available_versions = {v.lower() for v in _VERSION.findall(deployment["description"])}
    if requested_versions - available_versions:
        raise DeskError("out_of_scope")
    log, symptom = match
    citations = [
        {"id": f"change:{deployment['id']}", "text": deployment["description"],
         "source": f"db_pool_exhaustion/deploys · {deployment['service']} · {deployment['ts']}"},
        {"id": f"log:{log['id']}", "text": log["message"],
         "source": f"db_pool_exhaustion/logs · {log['service']} · {log['ts']}"},
    ]
    observation = (f"{timestamp(deployment):%H:%M}의 변경 기록은 "
                   f"“{deployment['description']}”입니다 [{citations[0]['id']}]. "
                   f"{timestamp(log):%H:%M}에 {symptom.removesuffix('.')} [{citations[1]['id']}].")
    return deployment, log, observation, citations


def document_citation(doc):
    ref = hashlib.sha256(doc["text"].encode()).hexdigest()[:10]
    return {"id": f"doc:{doc['doc']}:{ref}", "text": doc["text"],
            "source": f"postmortems/{doc['doc']}.md · {doc['section']}"}


def verify(steps, question: str = ""):
    data = {step["tool"]: step["output"] for step in steps}
    deployment, log, observation, citations = current_evidence(data, question)
    docs = unique_records(data["search_past_incidents"], lambda r: (r["doc"], r["section"], r["text"]))
    historical = next(((d, quote) for d in docs
                       if (quote := historical_quote(d, log, deployment))), None)
    if not historical:
        raise DeskError("insufficient_evidence")
    doc, quote = historical
    citations.append(document_citation(doc))
    answer = (f"{observation}\n\n유사 장애 보고서의 ‘{doc['section']}’에는 "
              f"“{quote}”라고 기록돼 있습니다 [{citations[2]['id']}]. "
              "이번 장애에서는 이 배포로 바뀐 쿼리를 우선 원인 후보로 볼 수 있습니다.")
    return answer, citations
