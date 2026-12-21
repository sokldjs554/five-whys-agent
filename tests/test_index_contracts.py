"""Exercise the real JSON boundary and repeated index growth."""
import io
import json

import numpy as np
import pytest

from fivewhys.rag import served
from fivewhys.rag.vectorstore import VectorStore


def test_growth_preserves_original_rows_and_scope():
    source = np.random.default_rng(12).normal(size=(2077, 24)).astype(np.float32)
    source /= np.linalg.norm(source, axis=1, keepdims=True)
    store = VectorStore(24)
    for start in range(0, len(source), 32):
        block = source[start:start+32].copy()
        store.add_batch(list(range(start, start + len(block))), block)
        block[:] = 0
    assert len(store) == len(source)
    for n in (0, 115, 2048, 2076):
        q = source[n]
        expected = np.argsort(-(source @ q))[:8].tolist()
        assert [i for i, _ in store.search(q, 8)] == expected
        assert store.search(q, 8, allowed_ids={n})[0][0] == n
    assert store.search(source[0], 0) == []
    assert store.search(source[0], -1) == []
    assert store.search(source[0], allowed_ids=set()) == []


def test_invalid_batch_leaves_existing_search_intact():
    store = VectorStore(2)
    store.add(3, [1, 0])
    for rows in [[[0, 1], [1, 0]], [[np.nan, 0]], [[0, np.inf]], [[1]]]:
        with pytest.raises(ValueError):
            store.add_batch([4], rows)
    assert store.search([-1, 0], 5) == [(3, -1.0)]
    assert len(store) == 1


@pytest.mark.parametrize("model,value", [
    ("different-encoder", 1), (None, 1),
    ("paraphrase-multilingual-MiniLM-L12-v2", True),
    ("paraphrase-multilingual-MiniLM-L12-v2", "1"),
])
def test_incompatible_encoder_is_rejected(monkeypatch, model, value):
    payload = {"model": model, "vectors": [[value] + [0] * 383]}
    monkeypatch.setattr(served, "urlopen", lambda *a, **kw: io.BytesIO(json.dumps(payload).encode()))
    with pytest.raises(ValueError):
        served.ServedEmbedder("http://127.0.0.1/embeddings").embed("주문 지연")


def test_expected_encoder_is_accepted(monkeypatch):
    payload = {"model":"paraphrase-multilingual-MiniLM-L12-v2", "vectors":[[1] + [0]*383]}
    monkeypatch.setattr(served, "urlopen", lambda *a, **kw: io.BytesIO(json.dumps(payload).encode()))
    assert served.ServedEmbedder("http://127.0.0.1/embeddings").embed("지연") == payload["vectors"][0]


def test_repeated_growth_does_not_reallocate_for_every_batch():
    store = VectorStore(2)
    allocations = 0
    for i in range(257):
        previous = store._matrix
        store.add(i, [1, 0])
        allocations += previous is not store._matrix
    assert allocations <= 10
    assert len(store.search([1, 0], 500)) == 257
