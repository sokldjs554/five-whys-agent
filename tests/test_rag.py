from dataclasses import replace
from pathlib import Path

import pytest

from fivewhys.rag.chunker import chunk_markdown
from fivewhys.rag.embedder import HashingEmbedder
from fivewhys.rag import retriever as retrieval
from fivewhys.rag.retriever import HybridRetriever, RetrievedChunk, rrf_fuse
from fivewhys.rag.vectorstore import VectorStore
from fivewhys.store.db import LogStore

DOC = """# 장애 보고서: 커넥션 풀 고갈

## 요약
slow query로 인해 connection pool이 고갈되었다.

## 재발 방지 대책
- 인덱스 추가
- 커넥션 풀 알람 추가
"""


def test_chunk_by_sections():
    chunks = chunk_markdown("doc1", DOC)
    sections = {c.section for c in chunks}
    assert "요약" in sections
    assert "재발 방지 대책" in sections
    # 섹션 제목이 청크 본문에 포함되어 검색 신호가 된다
    summary = next(c for c in chunks if c.section == "요약")
    assert "요약" in summary.text


def test_long_section_split_with_overlap():
    long_doc = "# t\n\n## 본문\n\n" + "\n\n".join(f"문단 {i} " + "x" * 200 for i in range(10))
    chunks = chunk_markdown("doc2", long_doc, max_chars=500, overlap_chars=50)
    body_chunks = [c for c in chunks if c.section == "본문"]
    assert len(body_chunks) >= 3
    assert all(len(c.text) <= 700 for c in body_chunks)


def test_embedder_deterministic_and_normalized():
    emb = HashingEmbedder(dim=256)
    v1 = emb.embed("HikariPool connection timeout")
    v2 = emb.embed("HikariPool connection timeout")
    assert v1 == v2
    norm = sum(x * x for x in v1) ** 0.5
    assert abs(norm - 1.0) < 1e-6


def test_embedder_similarity_ordering():
    emb = HashingEmbedder()
    q = emb.embed("connection pool exhausted timeout")
    similar = emb.embed("database connection pool timeout errors")
    unrelated = emb.embed("certificate expired tls handshake failure")
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    assert dot(q, similar) > dot(q, unrelated)


def test_rrf_prefers_doc_in_both_rankings():
    fused = rrf_fuse([[1, 2, 3], [3, 1, 4]], top_k=4)
    ids = [i for i, _ in fused]
    assert ids[0] == 1  # 두 랭킹 모두 상위 → 최상위


def test_hybrid_retriever_end_to_end():
    store = LogStore()
    emb = HashingEmbedder(dim=256)
    retriever = HybridRetriever(store, emb, VectorStore(dim=256))
    retriever.index_chunk("pool-doc", "요약", "slow query로 connection pool 고갈, HikariPool timeout")
    retriever.index_chunk("cert-doc", "요약", "TLS certificate expired, SSL handshake 실패")
    retriever.index_chunk("disk-doc", "요약", "No space left on device, 디스크 용량 고갈")

    results = retriever.search("HikariPool connection pool 고갈", k=2)
    assert results
    assert results[0].doc == "pool-doc"
    store.close()


def test_scoped_retrieval_reads_fused_rows_only(monkeypatch):
    store = LogStore()
    retriever = HybridRetriever(store, HashingEmbedder(dim=32), VectorStore(dim=32))
    retriever.index_chunk("other", "요약", "gateway timeout")
    for section in ("요약", "근본 원인"):
        retriever.index_chunk("selected", section, "gateway timeout")
    requests = []
    original = store.chunks_by_id

    def fetch(ids):
        requests.append(ids)
        return original(ids)

    monkeypatch.setattr(store, "chunks_by_id", fetch)
    result = retriever.search("timeout", k=1, doc="selected", section="근본 원인")
    assert [(r.doc, r.section) for r in result] == [("selected", "근본 원인")]
    assert requests == [[result[0].chunk_id]]
    assert retriever.search("timeout", doc="missing") == []
    store.close()


@pytest.fixture
def report_retriever():
    store = LogStore()
    retriever = HybridRetriever(store, HashingEmbedder(), VectorStore(dim=512))
    reports = Path(__file__).resolve().parents[1] / "src/fivewhys/data/postmortems"
    for path in sorted(reports.glob("*.md")):
        retriever.index_chunks(chunk_markdown(path.name, path.read_text(encoding="utf-8")))
    try:
        yield retriever
    finally:
        store.close()


@pytest.mark.parametrize(("query", "expected_doc"), [
    (
        "캐시를 재시작한 뒤 DB에 부하가 몰린 근본 원인은?",
        "2025-01-17-cache-stampede.md",
    ),
    (
        "Redis를 재기동한 직후 캐시 미스로 데이터베이스 요청이 폭증한 원인을 찾아줘.",
        "2025-01-17-cache-stampede.md",
    ),
    (
        "DB 연결 풀이 고갈되어 주문 요청이 대기하다 실패한 원인은?",
        "2025-11-14-db-connection-pool.md",
    ),
    (
        "TLS 인증서 만료로 로그인이 실패한 장애의 원인은?",
        "2025-03-30-tls-cert-expiry.md",
    ),
])
def test_report_reranking_matches_incident_symptoms(report_retriever, query, expected_doc):
    results = report_retriever.search(query, k=4)

    assert results
    assert results[0].doc == expected_doc
    assert len(results) <= 4


def test_reranking_can_promote_a_fifth_candidate_before_final_limit(monkeypatch):
    store = LogStore()
    embedder = HashingEmbedder(dim=32)
    vectors = VectorStore(dim=32)
    retriever = HybridRetriever(store, embedder, vectors)
    texts = [
        "롤백 배포가 실패하여 이전 버전으로 복구하지 못했다.",
        "로그 파일이 디스크 용량을 모두 사용하여 쓰기 작업이 실패했다.",
        "느린 SQL 쿼리가 연결을 점유하여 DB 커넥션 풀이 고갈되었다.",
        "DNS 조회가 실패하여 서비스 이름을 해석하지 못했다.",
        "캐시 재시작으로 캐시 미스가 폭증했고, DB에 요청이 몰리는 cache stampede가 발생했다.",
    ]
    ids = [retriever.index_chunk(f"report-{i}", "근본 원인", text) for i, text in enumerate(texts)]
    monkeypatch.setattr(store, "search_chunks", lambda *args, **kwargs: [{"id": cid} for cid in ids])
    monkeypatch.setattr(vectors, "search", lambda *args, **kwargs: [(cid, 1.0 / (i + 1)) for i, cid in enumerate(ids)])

    try:
        results = retriever.search("캐시 재시작 뒤 DB 부하가 폭증한 원인은?", k=4, candidates=20)

        assert results[0].chunk_id == ids[4]
        assert len(results) == 4
    finally:
        store.close()


def test_relevance_score_prefers_matching_body_over_a_larger_rrf_score():
    query = "캐시 재시작 이후 DB 부하가 몰린 원인은?"
    matching = RetrievedChunk(1, "report-a", "근본 원인", "캐시 재시작 후 캐시 미스가 폭증하여 DB 요청이 몰렸다.", 0.030)
    unrelated = RetrievedChunk(2, "report-b", "근본 원인", "디스크 용량 고갈로 로그 파일을 기록하지 못했다.", 0.033)

    assert retrieval.relevance_score(query, matching) > retrieval.relevance_score(query, unrelated)


def test_relevance_score_uses_rrf_when_content_is_equally_relevant():
    chunk = RetrievedChunk(1, "report", "요약", "HikariPool connection pool 고갈", 0.01)

    assert retrieval.relevance_score("커넥션 풀 고갈", replace(chunk, score=0.03)) > retrieval.relevance_score("커넥션 풀 고갈", chunk)


@pytest.mark.parametrize(("query", "preferred_section", "other_section"), [
    ("캐시 장애의 근본 원인은?", "근본 원인", "재발 방지 대책"),
    ("캐시 장애의 재발 방지 대책은?", "재발 방지 대책", "타임라인 (KST)"),
])
def test_relevance_score_matches_question_intent_to_section(query, preferred_section, other_section):
    chunk = RetrievedChunk(1, "report", preferred_section, "캐시 재시작 절차에 워밍 단계가 필요하다.", 0.03)

    assert retrieval.relevance_score(query, chunk) > retrieval.relevance_score(query, replace(chunk, section=other_section))


def test_reranking_keeps_input_order_on_ties_without_mutating_candidates():
    candidates = [
        RetrievedChunk(cid, f"report-{cid}", "요약", "connection pool exhausted", 0.03)
        for cid in (31, 4, 19)
    ]
    original = [replace(chunk) for chunk in candidates]

    results = retrieval.rerank_results("connection pool exhausted", candidates, k=2)

    assert [chunk.chunk_id for chunk in results] == [31, 4]
    assert candidates == original


def test_reranking_returns_empty_when_no_candidates():
    assert retrieval.rerank_results("인증서 만료", [], k=4) == []


def test_search_returns_empty_when_no_documents():
    store = LogStore()
    retriever = HybridRetriever(store, HashingEmbedder(dim=32), VectorStore(dim=32))
    try:
        assert retriever.search("인증서 만료", k=4) == []
    finally:
        store.close()


@pytest.mark.parametrize("k", [-2, 0, 1, 2, 10])
def test_reranking_limits_result_count(k):
    candidates = [RetrievedChunk(i, f"report-{i}", "요약", "connection pool exhausted", 0.03) for i in range(3)]

    results = retrieval.rerank_results("connection pool exhausted", candidates, k=k)

    assert len(results) == min(max(k, 0), len(candidates))


@pytest.mark.parametrize("k", [-2, 0, 1, 2, 10])
def test_search_limits_result_count(k):
    store = LogStore()
    retriever = HybridRetriever(store, HashingEmbedder(dim=32), VectorStore(dim=32))
    for i in range(3):
        retriever.index_chunk(f"report-{i}", "요약", "connection pool exhausted")
    try:
        assert len(retriever.search("connection pool exhausted", k=k)) == min(max(k, 0), 3)
    finally:
        store.close()


@pytest.mark.parametrize(("filters", "expected"), [
    ({"doc": "selected"}, {("selected", "요약"), ("selected", "근본 원인")}),
    ({"section": "근본 원인"}, {("selected", "근본 원인"), ("other", "근본 원인")}),
    ({"doc": "selected", "section": "근본 원인"}, {("selected", "근본 원인")}),
])
def test_reranking_preserves_document_and_section_filters(filters, expected):
    store = LogStore()
    retriever = HybridRetriever(store, HashingEmbedder(dim=32), VectorStore(dim=32))
    for doc in ("selected", "other"):
        for section in ("요약", "근본 원인"):
            retriever.index_chunk(doc, section, "캐시 재시작 이후 캐시 미스로 DB 요청이 폭증했다.")
    try:
        results = retriever.search("캐시 재시작 이후 DB 부하가 몰린 원인은?", k=10, **filters)

        assert {(chunk.doc, chunk.section) for chunk in results} == expected
    finally:
        store.close()


@pytest.mark.parametrize(("query", "expected_doc"), [
    (
        "주문 조회에서 DB 커넥션이 고갈된 이유가 뭐야?",
        "2025-11-14-db-connection-pool.md",
    ),
    (
        "상품 조회에서 DB 커넥션이 고갈된 이유가 뭐야?",
        "2025-01-17-cache-stampede.md",
    ),
    (
        "결제 서비스의 메모리가 고갈되어 재시작된 이유는?",
        "2025-09-02-payment-oom.md",
    ),
])
def test_service_context_distinguishes_reports_with_shared_symptoms(
    report_retriever, query, expected_doc
):
    results = report_retriever.search(query, k=4)

    assert results
    assert results[0].doc == expected_doc


@pytest.mark.parametrize("query", [
    "주문 알림 지연이 DB 때문이 아니라면?",
    "주문 알림 지연에서 DB를 제외하고 조사해 줘.",
    "주문 알림 지연은 DB와 관련 없는 장애야.",
])
def test_excluded_database_cause_keeps_notification_report_first(report_retriever, query):
    results = report_retriever.search(query, k=4)

    assert results
    assert results[0].doc == "2024-10-19-kafka-consumer-lag.md"


@pytest.mark.parametrize("query", [
    "알림 지연이 DB 때문이 아니라면?",
    "알림 지연에서 DB를 제외하고 조사해 줘.",
    "알림 지연은 DB와 관련 없는 장애야.",
])
def test_negated_database_is_not_positive_relevance_evidence(query):
    database = RetrievedChunk(
        1, "report-a", "근본 원인",
        "알림 요청의 DB 조회가 지연되었다. DB slow query 때문에 알림 처리가 지연되었다.",
        0.03,
    )
    consumer = RetrievedChunk(
        2, "report-b", "근본 원인",
        "알림 컨슈머의 Kafka consumer lag 때문에 알림 요청 처리가 지연되었다.",
        0.03,
    )

    assert retrieval.relevance_score(query, consumer) > retrieval.relevance_score(query, database)


@pytest.mark.parametrize("query", [
    "알림 지연이 DB 때문에 발생했어?",
    "알림 지연은 DB 때문이고 Kafka와 관련 없는 장애야.",
    "DB 연결이 안 된다",
    "DB를 제외하지 말고 조사해 줘.",
    "DB 때문이 아닌가?",
    "DB가 원인이 아닌지 확인해 줘.",
])
def test_affirmed_database_cause_keeps_its_relevance_signal(query):
    database = RetrievedChunk(
        1, "report-a", "근본 원인",
        "알림 요청의 DB 조회가 지연되었다. DB slow query 때문에 알림 처리가 지연되었다.",
        0.03,
    )
    consumer = RetrievedChunk(
        2, "report-b", "근본 원인",
        "알림 컨슈머의 Kafka consumer lag 때문에 알림 요청 처리가 지연되었다.",
        0.03,
    )

    assert retrieval.relevance_score(query, database) > retrieval.relevance_score(query, consumer)


@pytest.mark.parametrize(("query", "expected_doc"), [
    ("캐시 스탬피드 재발 방지 대책", "2025-01-17-cache-stampede.md"),
    ("커넥션 풀 고갈 재발 방지 대책", "2025-11-14-db-connection-pool.md"),
])
def test_explicit_prevention_request_prefers_the_correct_report_section(
    report_retriever, query, expected_doc
):
    results = report_retriever.search(query, k=4)

    assert results
    assert (results[0].doc, results[0].section) == (expected_doc, "재발 방지 대책")


def test_question_about_failed_prevention_keeps_cause_intent(report_retriever):
    results = report_retriever.search("TLS 인증서 만료를 방지하지 못한 근본 원인은?", k=4)

    assert (results[0].doc, results[0].section) == (
        "2025-03-30-tls-cert-expiry.md", "근본 원인"
    )


@pytest.mark.parametrize("batch_index", [False, True])
@pytest.mark.parametrize("reopen_retriever", [False, True])
def test_section_without_service_name_uses_its_report_summary(
    batch_index, reopen_retriever
):
    store = LogStore()
    embedder = HashingEmbedder(dim=64)
    vectors = VectorStore(dim=64)
    retriever = HybridRetriever(store, embedder, vectors)
    common_cause = "DB 커넥션의 점유가 길어져 신규 요청이 타임아웃됐다."
    summaries = [
        ("report-a", "상품 조회 API 장애 보고서. 상품 서비스의 DB 커넥션이 고갈되었다."),
        ("report-b", "주문 조회 API 장애 보고서. 주문 서비스의 DB 커넥션이 고갈되었다."),
    ]
    for doc, summary in summaries:
        if batch_index:
            retriever.index_chunks(chunk_markdown(
                doc, f"## 요약\n\n{summary}\n\n## 근본 원인\n\n{common_cause}"
            ))
        else:
            retriever.index_chunk(doc, "요약", summary)
            retriever.index_chunk(doc, "근본 원인", common_cause)
    if reopen_retriever:
        retriever = HybridRetriever(store, embedder, vectors)

    try:
        results = retriever.search(
            "주문 조회에서 DB 커넥션이 고갈된 근본 원인은?",
            k=2,
            section="근본 원인",
        )

        assert [result.doc for result in results] == ["report-b", "report-a"]
        assert all(result.section == "근본 원인" for result in results)
        assert all("주문" not in result.text and "상품" not in result.text for result in results)
    finally:
        store.close()


def test_explicit_summary_service_outranks_incidental_timeline_service():
    store = LogStore()
    embedder = HashingEmbedder(dim=64)
    retriever = HybridRetriever(store, embedder, VectorStore(dim=64))
    common_cause = "DB 커넥션의 점유가 길어져 신규 요청이 타임아웃됐다."
    retriever.index_chunks(chunk_markdown(
        "report-a",
        "## 요약\n\n상품 서비스에서 간헐적인 장애가 발생했다."
        "\n\n## 타임라인\n\npayment-service의 상태를 점검했다."
        f"\n\n## 근본 원인\n\n{common_cause}",
    ))
    retriever.index_chunks(chunk_markdown(
        "report-b",
        "## 요약\n\n결제 서비스에서 DB 커넥션 고갈로 요청이 실패했다."
        f"\n\n## 근본 원인\n\n{common_cause}",
    ))

    try:
        results = retriever.search(
            "결제 서비스에서 DB 커넥션이 고갈된 근본 원인은?",
            k=2,
            section="근본 원인",
        )

        assert [result.doc for result in results] == ["report-b", "report-a"]
        assert all(result.section == "근본 원인" for result in results)
    finally:
        store.close()


def test_plural_order_notifications_selects_notification_service():
    notification = RetrievedChunk(
        1, "report-a", "요약", "알림 서비스의 요청 처리가 지연되었다.", 0.03,
    )
    order = RetrievedChunk(
        2, "report-b", "요약", "주문 서비스의 요청 처리가 지연되었다.", 0.03,
    )

    assert retrieval.relevance_score("order notifications", notification) > retrieval.relevance_score(
        "order notifications", order
    )


@pytest.mark.parametrize("query", [
    "DB를 제외하고 주문 알림 지연을 조사해줘",
    "DB는 제외하고 주문 알림 지연을 조사해줘",
    "MySQL은 제외하고 주문 알림 지연을 조사해줘",
    "주문 알림 지연 원인이 DB가 아니면?",
])
def test_negation_particles_and_conditionals_keep_notification_report_first(
    report_retriever, query
):
    results = report_retriever.search(query, k=4)

    assert results
    assert results[0].doc == "2024-10-19-kafka-consumer-lag.md"


@pytest.mark.parametrize("query", [
    "DB는 제외하지 말고 알림 지연을 조사해 줘.",
    "알림 지연의 원인이 DB가 아닌가?",
    "알림 지연에서 DB가 원인이 아닌 것은 아니다.",
])
def test_negation_expansion_preserves_non_excluding_expressions(query):
    database = RetrievedChunk(
        1, "report-a", "근본 원인",
        "알림 요청의 DB 조회가 지연되었다. DB slow query로 처리가 늦어졌다.",
        0.03,
    )
    consumer = RetrievedChunk(
        2, "report-b", "근본 원인",
        "알림 컨슈머의 Kafka consumer lag로 요청 처리가 지연되었다.",
        0.03,
    )

    assert retrieval.relevance_score(query, database) > retrieval.relevance_score(query, consumer)


@pytest.mark.parametrize("query", ["근본 원인", "재발 방지 대책"])
def test_intent_only_query_uses_explicit_document_and_section_scope(query):
    store = LogStore()
    retriever = HybridRetriever(store, HashingEmbedder(dim=64), VectorStore(dim=64))
    for doc in ("selected", "other"):
        for section in ("요약", "근본 원인", "재발 방지 대책"):
            retriever.index_chunk(doc, section, "요청 처리 과정에서 연결 관리 설정을 확인했다.")

    try:
        results = retriever.search(query, doc="selected", section=query, k=4)

        assert [(result.doc, result.section) for result in results] == [("selected", query)]
        doc_results = retriever.search(query, doc="selected", k=4)
        assert {(result.doc, result.section) for result in doc_results} == {
            ("selected", name) for name in ("요약", "근본 원인", "재발 방지 대책")
        }
        section_results = retriever.search(query, section=query, k=4)
        assert {(result.doc, result.section) for result in section_results} == {
            (name, query) for name in ("selected", "other")
        }
        assert retriever.search(query, doc="missing", section=query) == []
        assert retriever.search(query, doc="selected", section="missing") == []
        assert retriever.search(query) == []
    finally:
        store.close()


@pytest.mark.parametrize("query", ["", " \t\n "])
def test_blank_query_is_empty_even_with_document_and_section_scope(query):
    store = LogStore()
    retriever = HybridRetriever(store, HashingEmbedder(dim=64), VectorStore(dim=64))
    retriever.index_chunk("selected", "근본 원인", "요청 처리 중 연결이 고갈되었다.")

    try:
        assert retriever.search(query, doc="selected", section="근본 원인") == []
    finally:
        store.close()


@pytest.mark.parametrize("summary_first", [False, True])
@pytest.mark.parametrize("batch_index", [False, True])
@pytest.mark.parametrize("reopen_retriever", [False, True])
def test_service_less_summary_preserves_impact_section_service_context(
    summary_first, batch_index, reopen_retriever
):
    store = LogStore()
    embedder = HashingEmbedder(dim=64)
    vectors = VectorStore(dim=64)
    retriever = HybridRetriever(store, embedder, vectors)
    common_cause = "DB 커넥션의 점유가 길어져 신규 요청이 타임아웃됐다."
    for doc, service in (("report-a", "상품"), ("report-b", "주문")):
        sections = [
            ("영향", f"{service} 서비스의 요청이 실패했다."),
            ("요약", "연결 고갈로 요청 처리가 지연되었다."),
        ]
        if summary_first:
            sections.reverse()
        sections.append(("근본 원인", common_cause))
        if batch_index:
            document = "\n\n".join(f"## {section}\n\n{text}" for section, text in sections)
            retriever.index_chunks(chunk_markdown(doc, document))
        else:
            for section, text in sections:
                retriever.index_chunk(doc, section, text)

    if reopen_retriever:
        retriever = HybridRetriever(store, embedder, vectors)

    try:
        results = retriever.search(
            "주문 조회에서 DB 커넥션이 고갈된 근본 원인은?",
            k=2,
            section="근본 원인",
        )

        assert [result.doc for result in results] == ["report-b", "report-a"]
        assert all(result.section == "근본 원인" for result in results)
        assert all("주문" not in result.text and "상품" not in result.text for result in results)
    finally:
        store.close()


def test_cache_stampede_reranking(report_retriever):
    results = report_retriever.search(
        "캐시를 재시작한 뒤 DB에 부하가 몰린 근본 원인은?", k=4,
    )

    assert 1 <= len(results) <= 4
    assert results[0].doc == "2025-01-17-cache-stampede.md"


@pytest.mark.parametrize(("service", "expected_doc"), [
    ("주문", "2025-11-14-db-connection-pool.md"),
    ("상품", "2025-01-17-cache-stampede.md"),
])
def test_service_aware_ranking(report_retriever, service, expected_doc):
    results = report_retriever.search(
        f"{service} 조회에서 DB 커넥션이 고갈된 이유가 뭐야?", k=4,
    )

    assert results
    assert results[0].doc == expected_doc


@pytest.mark.parametrize("query", [
    "DB를 제외하고 주문 알림 지연을 조사해줘",
    "DB는 제외하고 주문 알림 지연을 조사해줘",
    "주문 알림 지연 원인이 DB가 아니면?",
])
def test_negated_query(report_retriever, query):
    results = report_retriever.search(query, k=4)

    assert results
    assert results[0].doc == "2024-10-19-kafka-consumer-lag.md"


@pytest.mark.parametrize(("query", "expected_doc"), [
    ("캐시 스탬피드 재발 방지 대책", "2025-01-17-cache-stampede.md"),
    ("커넥션 풀 고갈 재발 방지 대책", "2025-11-14-db-connection-pool.md"),
])
def test_prevention_intent(report_retriever, query, expected_doc):
    results = report_retriever.search(query, k=4)

    assert results
    assert (results[0].doc, results[0].section) == (expected_doc, "재발 방지 대책")


def test_empty_summary_service():
    store = LogStore()
    retriever = HybridRetriever(store, HashingEmbedder(dim=64), VectorStore(dim=64))
    for doc, service in (("report-a", "상품"), ("report-b", "주문")):
        retriever.index_chunk(doc, "영향", f"{service} 서비스의 조회 요청이 실패했다.")
        retriever.index_chunk(
            doc, "근본 원인", "DB 커넥션의 점유가 길어져 신규 요청이 타임아웃됐다.",
        )
    query = "주문 조회에서 DB 커넥션이 고갈된 근본 원인은?"

    try:
        before = retriever.search(query, k=2, section="근본 원인")
        assert [result.doc for result in before] == ["report-b", "report-a"]

        for doc in ("report-a", "report-b"):
            retriever.index_chunk(doc, "요약", "연결 고갈로 요청 처리가 지연되었다.")
        after = retriever.search(query, k=2, section="근본 원인")

        assert [result.doc for result in after] == ["report-b", "report-a"]
        assert all(result.section == "근본 원인" for result in after)
    finally:
        store.close()


@pytest.mark.parametrize(("query", "section"), [
    ("근본 원인", "근본 원인"),
    ("재발 방지 대책", "재발 방지 대책"),
    ("DB를 제외하고 근본 원인", "근본 원인"),
])
def test_scoped_intent_search(report_retriever, query, section):
    doc = "2025-11-14-db-connection-pool.md"

    results = report_retriever.search(query, k=4, doc=doc, section=section)

    assert [(result.doc, result.section) for result in results] == [(doc, section)]
    assert report_retriever.search(query, doc="missing", section=section) == []


@pytest.mark.parametrize("query", [
    "DB를 제외하고",
    "DB를 제외하고.",
    "DB가 아니면?",
    "DB를 제외하고 조사해 줘",
])
def test_exclusion_only_query(report_retriever, query):
    doc = "2025-11-14-db-connection-pool.md"

    assert report_retriever.search(query, k=4, doc=doc) == []
    assert report_retriever.search(query, k=4, section="근본 원인") == []
    assert report_retriever.search(query, k=4, doc=doc, section="근본 원인") == []


def test_rerank_stable_ties():
    candidates = [
        RetrievedChunk(cid, f"report-{cid}", "요약", "connection pool exhausted", 0.03)
        for cid in (9, 2, 7, 1)
    ]

    results = retrieval.rerank_results("connection pool exhausted", candidates, k=3)

    assert [result.chunk_id for result in results] == [9, 2, 7]
    assert len({result.score for result in results}) == 1


def test_rerank_preserves_input():
    candidates = [
        RetrievedChunk(1, "report-a", "요약", "TLS 인증서가 만료되었다.", 0.03),
        RetrievedChunk(2, "report-b", "요약", "connection pool exhausted", 0.02),
        RetrievedChunk(3, "report-c", "요약", "디스크 용량이 고갈되었다.", 0.01),
    ]
    snapshot = [replace(candidate) for candidate in candidates]
    original_objects = tuple(candidates)

    results = retrieval.rerank_results("connection pool exhausted", candidates, k=2)

    assert results[0].chunk_id == 2
    assert len(candidates) == len(original_objects)
    assert all(current is original for current, original in zip(candidates, original_objects))
    assert candidates == snapshot
    assert all(result is not original for result in results for original in original_objects)
    results[0].text = "반환 객체만 수정"
    results[0].score = -1.0
    assert candidates == snapshot


@pytest.mark.parametrize("query", ["", " \t\n "])
def test_empty_query(report_retriever, query):
    assert report_retriever.search(query, k=4) == []
    assert report_retriever.search(
        query, k=4, doc="2025-11-14-db-connection-pool.md", section="근본 원인",
    ) == []
