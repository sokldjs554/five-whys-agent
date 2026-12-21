import pytest

from fivewhys.evaluation.ranking import (
    mean_reciprocal_rank, recall_at_k, reciprocal_rank,
)


def test_ranking():
    cases = [
        (["X", "A", "A", "B"], {"A", "B"}),
        (["B"], {"B"}),
        ([], {"C"}),
    ]
    ranked, relevant = cases[0]
    assert recall_at_k(ranked, relevant, 3) == pytest.approx(0.5)
    assert recall_at_k(ranked, relevant, 4) == pytest.approx(1.0)
    assert recall_at_k(ranked, relevant, 10) == pytest.approx(1.0)
    assert recall_at_k(*cases[1], 1) == pytest.approx(1.0)
    assert recall_at_k(*cases[2], 3) == pytest.approx(0.0)
    assert [reciprocal_rank(*case) for case in cases] == pytest.approx([0.5, 1.0, 0.0])
    assert reciprocal_rank(["X", "Y"], {"A"}) == pytest.approx(0.0)
    assert mean_reciprocal_rank(cases) == pytest.approx(0.5)
    assert mean_reciprocal_rank(iter(cases)) == pytest.approx(0.5)


def test_invalid_ranking():
    for k in (0, -1):
        with pytest.raises(ValueError):
            recall_at_k(["A"], {"A"}, k)
    for ranked in ([], ["A"]):
        with pytest.raises(ValueError):
            recall_at_k(ranked, set(), 1)
        with pytest.raises(ValueError):
            reciprocal_rank(ranked, set())
    with pytest.raises(ValueError):
        mean_reciprocal_rank([])
    with pytest.raises(ValueError):
        mean_reciprocal_rank(iter(()))
    with pytest.raises(ValueError):
        mean_reciprocal_rank([(["A"], set())])
