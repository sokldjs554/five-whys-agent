"""Time warmed HybridRetriever.search on repeated, labeled postmortem chunks."""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import platform
from time import perf_counter_ns

import numpy as np

from fivewhys.pipeline import DEFAULT_POSTMORTEM_DIR
from fivewhys.rag.chunker import chunk_markdown
from fivewhys.rag.embedder import HashingEmbedder
from fivewhys.rag.retriever import HybridRetriever
from fivewhys.rag.vectorstore import VectorStore
from fivewhys.store.db import LogStore


def measure(repeats, copies):
    chunks = [c for p in sorted(DEFAULT_POSTMORTEM_DIR.glob("*.md"))
              for c in chunk_markdown(p.stem, p.read_text())]
    store = LogStore()
    encoder = HashingEmbedder(dim=512)
    vectors = VectorStore(encoder.dim)
    retriever = HybridRetriever(store, encoder, vectors)
    # Copies share the same text and encoder result. Only search is timed.
    batch = [encoder.embed(c.text) for c in chunks]
    ids = [store.add_chunk(f"{i}/{c.doc}", c.section, c.text)
           for i in range(copies) for c in chunks]
    vectors.add_batch(ids, np.tile(np.asarray(batch, dtype=np.float32), (copies, 1)))
    rows = []
    for scope in ("all", "section", "report"):
        filters = {"all": {}, "section": {"section": "근본 원인"},
                   "report": {"doc": f"0/{chunks[0].doc}"}}[scope]
        for query in ("HikariPool connection pool", "주문 서비스 지연", "TLS handshake"):
            def search():
                return retriever.search(query, k=5, **filters)
            expected = [asdict(r) for r in search()]
            assert expected
            samples = []
            for _ in range(repeats):
                start = perf_counter_ns()
                result = search()
                samples.append((perf_counter_ns() - start)/1e6)
                assert [asdict(r) for r in result] == expected
            digest = hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()
            rows.append(dict(scope=scope, query=query, ms=samples, result_sha256=digest))
    store.close()
    return dict(copies=copies, chunks=len(ids), repeats=repeats, python=platform.python_version(),
                numpy=np.__version__, blas_threads=os.environ.get("OPENBLAS_NUM_THREADS"), rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps([measure(10, n) for n in (1, 512)], indent=2)+"\n")
