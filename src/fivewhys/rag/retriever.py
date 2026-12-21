"""하이브리드 검색 (BM25 + 벡터), RRF 후보 결합 및 관련성 재정렬.

Elasticsearch의 hybrid search가 쓰는 것과 같은 Reciprocal Rank Fusion을
사용한다: score(d) = Σ 1 / (rrf_k + rank_i(d))

- BM25(키워드)는 정확한 용어 매칭(예: "HikariPool")에 강하고
- 벡터 검색은 표현이 달라도 의미가 겹치는 문서를 찾아준다
두 랭킹을 점수 스케일 보정 없이 순위만으로 합치는 것이 RRF의 장점이다.
최종 반환 전에는 후보 본문의 핵심어·장애 증상·질문 의도를 함께 비교한다.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import re

from fivewhys.rag.chunker import Chunk
from fivewhys.rag.embedder import Embedder
from fivewhys.rag.vectorstore import VectorStore
from fivewhys.store.db import LogStore


@dataclass
class RetrievedChunk:
    chunk_id: int
    doc: str
    section: str
    text: str
    score: float


_WORDS = re.compile(r"[a-z0-9_]+|[가-힣]+")
_PARTICLE = re.compile(r"(?:으로|에서|에게|까지|부터|처럼|보다|을|를|이|가|은|는|에|의|로|와|과|도)$")
_STOP_WORDS = frozenset(
    "the a an is are was were and or of to for in on with after before why what how "
    "root cause incident 원인 근본 이유 장애 문제 발생 관련 조사 분석 알려줘 해줘 "
    "해주세요 조사해 조사해줘 알려주세요 무엇 어떻게 이후 이전 뒤 후 대한 대해 "
    "재발 방지 대책 예방 방법 조치".split()
)

# 도메인 용어의 표현 차이만 정규화한다. 문서 이름이나 질문 전체는 사용하지 않는다.
_TOPICS = {
    name: re.compile(pattern, re.I)
    for name, pattern in {
        "cache": r"캐시|(?<![a-z0-9_])(?:cache|redis|memcached)(?![a-z0-9_])",
        "database": r"데이터베이스|(?<![a-z0-9_])(?:db|database|mysql|postgres(?:ql)?)(?![a-z0-9_])",
        "pool": r"(?:커넥션|연결)\s*풀|connection[ _-]*pool|hikaripool",
        "certificate": r"인증서|핸드셰이크|(?<![a-z0-9_])(?:certificate|cert|tls|ssl|handshake)(?![a-z0-9_])",
        "dns": r"리졸버|이름\s*해석|(?<![a-z0-9_])(?:dns|resolver)(?![a-z0-9_])",
        "disk": r"디스크|저장\s*공간|(?<![a-z0-9_])(?:disk|volume)(?![a-z0-9_])|no space left",
        "memory": r"메모리|힙|(?<![a-z0-9_])(?:memory|heap|oom\w*|outofmemoryerror)(?![a-z0-9_])",
        "consumer": r"컨슈머|소비자|(?<![a-z0-9_])(?:kafka|consumer|dlq)(?![a-z0-9_])",
        "rollback": r"롤백|(?<![a-z0-9_])rollback(?![a-z0-9_])",
        "routing": r"라우팅|(?<![a-z0-9_])routing(?![a-z0-9_])",
    }.items()
}
_SYMPTOMS = {
    name: re.compile(pattern, re.I)
    for name, pattern in {
        "restart": r"재시작|재기동|재부팅|restart|reboot",
        "exhaustion": r"고갈|포화|가득|꽉|exhaust|too many connections|no space left|disk full",
        "expiry": r"만료|expir|notafter",
        "timeout": r"타임아웃|timeout|timed\s*out",
        "overload": r"과부하|부하|폭증|폭주|몰리|몰린|몰렸|overload|surge|stampede|스탬피드",
        "latency": r"지연|느린|느려|슬로우|slow|latency|(?<![a-z])lag(?![a-z])",
    }.items()
}
_SERVICES = {
    name: re.compile(pattern, re.I)
    for name, pattern in {
        "order": r"주문|오더|(?<![a-z0-9_-])orders?(?:-service)?(?![a-z0-9_-])",
        "product": r"상품|카탈로그|(?<![a-z0-9_-])(?:products?|catalog)(?:-service)?(?![a-z0-9_-])",
        "payment": r"결제|(?<![a-z0-9_-])payments?(?:-service)?(?![a-z0-9_-])",
        "notification": r"알림|푸시|(?<![a-z0-9_-])(?:notifications?|notify)(?:-service)?(?![a-z0-9_-])",
        "shipping": r"배송|(?<![a-z0-9_-])shipping(?:-service)?(?![a-z0-9_-])",
        "inventory": r"재고|(?<![a-z0-9_-])inventory(?:-service)?(?![a-z0-9_-])",
        "profile": r"프로필|(?<![a-z0-9_-])(?:user|profile)-service(?![a-z0-9_-])",
        "authentication": r"로그인|인증\s*(?:서비스|게이트웨이|API)|(?<![a-z0-9_-])(?:login|auth(?:entication)?)(?:-service)?(?![a-z0-9_-])",
    }.items()
}
_NOTIFICATION_SUBJECT = re.compile(
    r"(?:주문|배송)(?:\s*[/·]\s*(?:주문|배송))*\s*(?:완료\s*|상태\s*)?알림"
    r"|(?:order|shipping)[ _-]+notifications?", re.I,
)
_SUMMARY_SECTION = re.compile(r"^(?:요약|개요|summary|overview)$", re.I)
_NEGATED_SUFFIX = re.compile(
    r"\s*(?:"
    r"(?:이|가|은|는)?\s*(?:때문|탓|원인)(?:이|가|은|는)?\s*"
    r"(?:아니라면|아니라고|아니라는|아니라|아니면|아니다|아니야|아닌(?!가|지)|아님)"
    r"|(?:이|가|은|는)?\s*(?:아니라면|아니라고|아니라는|아니라|아니면|아니다|아니야|아닌(?!가|지)|아님)"
    r"|(?:을|를|은|는)?\s*제외(?!하지\s*(?:마|말|않))(?:하고|하며|하면|한|해서|해)?"
    r"|(?:와|과)?\s*관련(?:이)?\s*없(?:다면|으면|는|다|어|고)?"
    r")", re.I,
)
_SECTION_INTENTS = tuple(
    (re.compile(question, re.I), re.compile(section, re.I))
    for question, section in (
        (r"원인|이유|왜|cause|why", r"근본\s*원인|5\s*whys?|root\s*cause"),
        (r"재발|방지|예방|대책|조치|prevent|mitigat", r"재발|방지|대책|prevent|action|mitigat"),
        (r"언제|시각|순서|타임라인|timeline|when", r"타임라인|timeline"),
        (r"영향|피해|범위|impact|affected", r"영향|impact"),
    )
)
_PREVENTION_REQUEST = re.compile(
    r"재발\s*방지|예방|방지\s*(?:대책|방법|조치)|대책|조치|prevent|mitigat", re.I,
)
_INTENT_REQUESTS = (
    _SECTION_INTENTS[0][0], _PREVENTION_REQUEST,
    _SECTION_INTENTS[2][0], _SECTION_INTENTS[3][0],
)


def _requested_intent(query: str) -> int | None:
    """실패 상황의 용어보다 질문의 마지막 명시적 요청을 우선한다."""
    matches = [(match.end(), index)
               for index, pattern in enumerate(_INTENT_REQUESTS)
               for match in pattern.finditer(query)]
    return max(matches)[1] if matches else None


def _query_signals(query: str) -> tuple[str, set[str]]:
    """명시적으로 부정·제외한 대상의 범위만 제거하고 그 개념을 보존한다."""
    spans: list[tuple[int, int]] = []
    excluded: set[str] = set()
    for kind, patterns in (("topic", _TOPICS), ("service", _SERVICES), ("symptom", _SYMPTOMS)):
        for name, pattern in patterns.items():
            for match in pattern.finditer(query):
                negation = _NEGATED_SUFFIX.match(query, match.end())
                if negation is None:
                    continue
                # 'DB가 원인이 아닌 것은 아니다'는 단순한 원인 제외가 아니다.
                if re.match(r"\s*(?:것(?:은|이)|게)\s*아니", query[negation.end():]):
                    continue
                spans.append((match.start(), negation.end()))
                excluded.add(f"{kind}:{name}")
    parts: list[str] = []
    end = 0
    for start, stop in sorted(spans):
        if start >= end:
            parts.append(query[end:start])
            parts.append(" ")
        end = max(end, stop)
    parts.append(query[end:])
    return "".join(parts).strip(), excluded


def _services(text: str) -> set[str]:
    notification_spans = [match.span() for match in _NOTIFICATION_SUBJECT.finditer(text)]
    services = set()
    for name, pattern in _SERVICES.items():
        for match in pattern.finditer(text):
            # '주문/배송 알림'의 주체는 알림 기능이며 주문 조회와 구분한다.
            if name in {"order", "shipping"} and any(
                start <= match.start() < end for start, end in notification_spans
            ):
                continue
            services.add(name)
    return services


def _keyword_features(text: str) -> set[str]:
    features: set[str] = set()
    for word in _WORDS.findall(text.casefold()):
        if re.fullmatch(r"[가-힣]+", word):
            stem = _PARTICLE.sub("", word)
            word = stem if len(stem) >= 2 else word
        if len(word) < 2 or word in _STOP_WORDS:
            continue
        features.add(word)
        # 조사와 어미가 붙어도 핵심 명사 일부를 비교할 수 있게 한다.
        if re.fullmatch(r"[가-힣]+", word):
            features.update(word[i:i + 2] for i in range(len(word) - 1))
    return features


def _concepts(text: str, patterns: dict[str, re.Pattern]) -> set[str]:
    return {name for name, pattern in patterns.items() if pattern.search(text)}


def _coverage(query_features: set[str], body_features: set[str]) -> float:
    return len(query_features & body_features) / len(query_features) if query_features else 0.0


def relevance_score(
    query: str, result: RetrievedChunk, *, document_services: set[str] | None = None
) -> float:
    """RRF 후보에 본문 관련성을 더한다. 반환값은 확률이 아닌 정렬 점수다.

    서비스가 명시되면 문서 서비스 일치에 20%를 배정한다. 명시적 재발 방지
    요청은 섹션 의도 30%, 증상 5%로 조정한다. 부정한 대상은 긍정 단서에서
    제외하고, 해당 대상을 다루는 후보에는 최대 0.15의 보조 감점을 적용한다.
    증상·섹션 가산은 본문 관련성에 비례하며 입력 score는 RRF 점수다.
    """
    positive, excluded = _query_signals(query)
    body, _ = _query_signals(result.text.removeprefix(result.section + "\n"))
    lexical = _coverage(_keyword_features(positive), _keyword_features(body))
    body_topics = _concepts(body, _TOPICS)
    body_symptoms = _concepts(body, _SYMPTOMS)
    topics = _coverage(_concepts(positive, _TOPICS), body_topics)
    symptoms = _coverage(_concepts(positive, _SYMPTOMS), body_symptoms)
    query_services = _services(positive)
    services = _services(body) if document_services is None else document_services
    service_match = _coverage(query_services, services) if services else 0.5
    related = max(lexical, topics)
    requested = _requested_intent(positive)
    intent = requested is not None and bool(_SECTION_INTENTS[requested][1].search(result.section))
    prevention = requested == 1
    if prevention:
        weights = (0.15, 0.25, 0.05, 0.30, 0.20) if query_services else (0.20, 0.40, 0.05, 0.30, 0.0)
    else:
        weights = (0.25, 0.30, 0.10, 0.10, 0.20) if query_services else (0.30, 0.40, 0.15, 0.10, 0.0)
    # 두 검색 목록, RRF 기본 k=60일 때 이론상 최대 점수는 2 / 61이다.
    prior = min(max(result.score, 0.0) / (2.0 / 61), 1.0)
    body_signals = ({f"topic:{name}" for name in body_topics}
                    | {f"symptom:{name}" for name in body_symptoms}
                    | {f"service:{name}" for name in services})
    penalty = 0.15 * _coverage(excluded, body_signals)
    signals = (lexical, topics, symptoms * related, intent * related, service_match)
    return max(0.0, sum(weight * signal for weight, signal in zip(weights, signals)) + 0.05 * prior - penalty)


def rerank_results(
    query: str, results: list[RetrievedChunk], k: int = 5, *,
    document_services: dict[str, set[str]] | None = None,
) -> list[RetrievedChunk]:
    """원본 후보를 보존하고 관련성 순으로 최대 k개 반환한다. 동점은 입력 순서다."""
    if k <= 0:
        return []
    context = document_services or {}
    scored = [replace(result, score=round(relevance_score(
        query, result, document_services=context.get(result.doc)
    ), 8)) for result in results]
    return sorted(scored, key=lambda result: result.score, reverse=True)[:k]


def rrf_fuse(
    rankings: list[list[int]], k: int = 60, top_k: int = 5
) -> list[tuple[int, float]]:
    """여러 랭킹(문서 id 순서 목록)을 RRF로 융합한다."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank + 1)
    ordered = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    return ordered[:top_k]


class HybridRetriever:
    def __init__(
        self, store: LogStore, embedder: Embedder, vector_store: VectorStore
    ) -> None:
        self._store = store
        self._embedder = embedder
        self._vectors = vector_store
        self._document_services: dict[str, set[str]] = {}
        self._service_priority: dict[str, int] = {}
        # 재연결한 저장소에서도 문서 문맥을 복원한다. 검색마다 전체를 읽지 않는다.
        for chunk in store.all_chunks():
            self._remember_services(chunk["doc"], chunk["section"], chunk["text"])

    def _remember_services(self, doc: str, section: str, text: str) -> None:
        positive, _ = _query_signals(text)
        services = _services(positive)
        # 서비스명이 없는 섹션은 기존 정보를 지우거나 후속 보완을 막지 않는다.
        if not services:
            return
        priority = 2 if _SUMMARY_SECTION.fullmatch(section.strip()) else 1
        current = self._service_priority.get(doc, 0)
        if priority > current:
            self._service_priority[doc] = priority
            self._document_services[doc] = services
        elif priority == current:
            self._document_services[doc].update(services)

    def index_chunk(self, doc: str, section: str, text: str) -> int:
        chunk_id = self._store.add_chunk(doc, section, text)
        self._vectors.add(chunk_id, self._embedder.embed(text))
        self._remember_services(doc, section, text)
        return chunk_id

    def index_chunks(self, chunks: list[Chunk]) -> None:
        for offset in range(0, len(chunks), 32):
            batch = chunks[offset:offset + 32]
            texts = [chunk.text for chunk in batch]
            embed_many = getattr(self._embedder, "embed_many", None)
            vectors = embed_many(texts) if embed_many else [self._embedder.embed(text) for text in texts]
            ids = [self._store.add_chunk(chunk.doc, chunk.section, chunk.text) for chunk in batch]
            self._vectors.add_batch(ids, vectors)
            for chunk in batch:
                self._remember_services(chunk.doc, chunk.section, chunk.text)

    def search(self, query: str, k: int = 5, candidates: int = 20, *,
               doc: str | None = None, section: str | None = None) -> list[RetrievedChunk]:
        if k <= 0 or not query.strip():
            return []
        search_query, _ = _query_signals(query)
        scoped = doc is not None or section is not None
        # 범위가 있어도 제외 후 핵심어 또는 명시적인 검색 의도가 남아야 한다.
        if not _keyword_features(search_query) and (
            not scoped or _requested_intent(search_query) is None
        ):
            return []
        candidate_limit = max(candidates, k)
        allowed_ids = self._store.scoped_chunk_ids(doc, section) if scoped else None
        bm25_ranking = [
            r["id"] for r in self._store.search_chunks(search_query, limit=candidate_limit, doc=doc, section=section)
        ]
        vec_ranking = [
            cid
            for cid, _ in self._vectors.search(self._embedder.embed(search_query), k=candidate_limit, allowed_ids=allowed_ids)
        ]
        fused = rrf_fuse([bm25_ranking, vec_ranking], top_k=candidate_limit)

        chunk_by_id = self._store.chunks_by_id([cid for cid, _ in fused])
        results: list[RetrievedChunk] = []
        for chunk_id, score in fused:
            c = chunk_by_id.get(chunk_id)
            if c:
                results.append(
                    RetrievedChunk(
                        chunk_id=chunk_id,
                        doc=c["doc"],
                        section=c["section"],
                        text=c["text"],
                        score=score,
                    )
                )
        return rerank_results(query, results, k=k, document_services=self._document_services)
