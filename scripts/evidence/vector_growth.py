"""CPU-only, seeded vector insertion benchmark. Each measurement runs in a fresh process."""
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
import time

import numpy as np

from fivewhys.rag.vectorstore import VectorStore

BASE = "aedfa7f310888ed3ab79bfe83bb3ca95958ec4c8"
FILE = "src/fivewhys/rag/vectorstore.py"
DIM = 384
BATCH = 32


def baseline():
    source = subprocess.check_output(["git", "show", BASE + ":" + FILE])
    if hashlib.sha256(source).hexdigest() != "f1789ef29320d2cd57e18a17fac4b0a874939feaed2ca70fc338b58d5c635365":
        raise ValueError("Unexpected baseline")
    scope = {}
    exec(compile(source, BASE + ":" + FILE, "exec"), scope)
    return scope["VectorStore"]


def measure(variant, n, seed):
    cls = VectorStore if variant == "growth" else baseline()
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((n, DIM), dtype=np.float32)
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    store = cls(DIM)
    start = time.perf_counter()
    for i in range(0, n, BATCH):
        store.add_batch(list(range(i, min(i + BATCH, n))), x[i:i+BATCH])
    elapsed = time.perf_counter() - start
    if len(store) != n:
        raise AssertionError("Lost rows")
    timings, rankings = [], []
    for q in x[np.linspace(0, n-1, 12, dtype=int)]:
        start = time.perf_counter()
        result = store.search(q, 10)
        timings.append(round(1000 * (time.perf_counter() - start), 4))
        expected = np.argsort(-(x @ q))[:10].tolist()
        if [i for i, _ in result] != expected:
            raise AssertionError("Ranking drift")
        rankings.append(expected)
    return dict(variant=variant, rows=n, seed=seed, insert_ms=round(elapsed * 1000, 4),
                peak_process_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                search_ms=timings, top10=rankings)


def main():
    if sys.platform != "linux" or os.getenv("OPENBLAS_NUM_THREADS") != "1":
        raise SystemExit("Run on Linux with OPENBLAS_NUM_THREADS=1")
    if len(sys.argv) > 1:
        print(json.dumps(measure(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))))
        return
    quota = Path("/sys/fs/cgroup/cpu.max")
    records = []
    for n in [4096, 32768, 100000]:
        for seed in (42, 43, 44):
            variants = ["baseline", "growth"] if n < 100000 else ["growth"]
            for name in variants[::1 if seed % 2 == 0 else -1]:
                output = subprocess.check_output([sys.executable, __file__, name, str(n), str(seed)])
                row = json.loads(output)
                records.append(row)
                print(n, seed, name, row["insert_ms"], file=sys.stderr, flush=True)
    print(json.dumps(dict(baseline=BASE, source_sha256=hashlib.sha256(Path(FILE).read_bytes()).hexdigest(),
                          python=platform.python_version(), numpy=np.__version__, platform=platform.platform(),
                          cpu_max=quota.read_text().strip() if quota.exists() else None,
                          batch=BATCH, dim=DIM, runs=records), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
