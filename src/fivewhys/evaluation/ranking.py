"""검색 품질 평가 실습. 문서 ID와 순위를 기준으로 계산합니다."""


def recall_at_k(ranked, relevant, k):
    """상위 k개 결과에서 찾은 서로 다른 정답 문서의 비율을 반환합니다."""
    if k <= 0:
        raise ValueError("k must be positive")
    relevant = set(relevant)
    if not relevant:
        raise ValueError("relevant must not be empty")
    retrieved = set(ranked[:k])
    return len(retrieved & relevant) / len(relevant)


def reciprocal_rank(ranked, relevant):
    """첫 정답의 원래 순위에 대한 역수를 반환합니다. 미검색은 0입니다."""
    relevant = set(relevant)
    if not relevant:
        raise ValueError("relevant must not be empty")
    for rank, document_id in enumerate(ranked, start=1):
        if document_id in relevant:
            return 1.0 / rank
    return 0.0


def mean_reciprocal_rank(cases):
    """질문별 (검색 순위, 정답 집합)의 RR을 동일한 가중치로 평균냅니다."""
    total = 0.0
    count = 0
    for ranked, relevant in cases:
        total += reciprocal_rank(ranked, relevant)
        count += 1
    if count == 0:
        raise ValueError("cases must not be empty")
    return total / count
