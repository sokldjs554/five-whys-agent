"""검색 품질 평가 실습. 문서 ID와 순위를 기준으로 계산합니다."""


def recall_at_k(ranked, relevant, k):
    # TODO[7A] 상위 k개를 먼저 자르고 중복을 제거한 뒤 정답 집합의 몇 개를 찾았는지 계산하세요.
    raise NotImplementedError("실습 7A 미작성")


def reciprocal_rank(ranked, relevant):
    # TODO[7B] 첫 정답의 순위는 1부터 셉니다. 미검색은 0입니다.
    raise NotImplementedError("실습 7B 미작성")


def mean_reciprocal_rank(cases):
    # TODO[7C] 각 질문의 RR을 재사용하세요. 질문이 하나도 없으면 ValueError입니다.
    raise NotImplementedError("실습 7C 미작성")
