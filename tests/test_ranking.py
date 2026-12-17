import pytest

from fivewhys.evaluation.ranking import (
    mean_reciprocal_rank, recall_at_k, reciprocal_rank,
)


def test_ranking():
    # TODO[7D] 중복 검색, 첫 순위, 결과 없음 사례를 직접 구성하고 수기로 계산한 값과 비교하세요.
    pytest.skip("실습 7D 미작성")


def test_invalid_ranking():
    # TODO[7E] k가 0 이하이거나 정답 집합 또는 평가 묶음이 비어 있는 경우를 검사하세요.
    pytest.skip("실습 7E 미작성")
