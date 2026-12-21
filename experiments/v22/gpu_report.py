"""Recalculate paired CPU/GPU notebook results using the Python standard library."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

RESULTS = Path(__file__).resolve().parent / "results"
DEFAULT = RESULTS / "colab-t4.json"
TASKS = ("planner", "encoder")
DEVICES = ("cpu", "cuda")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def summarize(data):
    # The original CPU run defines workloads and revisions only. Never mix latencies.
    reference = json.loads((RESULTS / "cpu.json").read_text(encoding="utf-8"))
    models = {p["task"]: p for p in reference["profiles"]}
    require(data["gpu"] and data["cuda"], "missing GPU metadata")
    for key in ("questions", "expected"):
        require(data[key] == reference[key], f"unexpected {key}")
    samples, peaks = {}, {}
    for profile in data["profiles"]:
        task, device = profile["task"], profile["device"]
        require(task in TASKS and device in DEVICES, "invalid profile")
        require((task, device) not in peaks, "duplicate profile")
        for k in ("model", "revision"):
            require(profile[k] == models[task][k], f"mismatched {k}")
        dtype = "torch.float16" if device == "cuda" else "torch.float32"
        require(profile["dtype"] == dtype, "unexpected precision")
        peak = profile["peak_allocated_bytes"]
        require((device == "cpu" and peak is None) or
                (device == "cuda" and type(peak) is int and peak > 0), "invalid peak")
        peaks[task, device] = peak
        for r in profile["runs"]:
            batch, run = r["batch"], r["run"]
            key = task, batch, device, run
            require(type(batch) is int and batch in (1, 4) and type(run) is int
                    and 0 <= run <= 3 and r["warmup"] is (run == 0), "invalid trial")
            require(key not in samples, "duplicate trial")
            require(0 < r["inference_ms"] <= r["http_ms"] and math.isfinite(r["http_ms"]),
                    "invalid duration")
            if task == "planner":
                require(len(r["output"]) == batch == r["tokens"], "invalid batch")
                hits = sum(a == b for a, b in zip(r["output"], data["expected"]))
                require(hits == r["correct"], "incorrect score")
            else:
                require(r["dim"] == 384 and len(r["norms"]) == len(r["first_similarity"]) == batch,
                        "invalid embedding")
                require(all(abs(n-1) <= 1e-4 for n in r["norms"]), "invalid norm")
                sims = r["first_similarity"]
                require(abs(sims[0]-1) <= 1e-4 and all(abs(v) <= 1.0001 for v in sims),
                        "invalid similarity")
            samples[key] = r
    require(len(samples) == 32, "expected 32 trials including warmups")
    rows = []
    for task in TASKS:
        for batch in (1, 4):
            row = dict(task=task, batch=batch)
            for device in DEVICES:
                warmup, *measured = [samples[task, batch, device, i] for i in range(4)]
                times = [r["http_ms"] for r in measured]
                row[device] = dict(warmup_ms=warmup["http_ms"], http_ms=median(times),
                                   min_ms=min(times), max_ms=max(times),
                                   inference_ms=median(r["inference_ms"] for r in measured),
                                   peak_mib=round(peaks[task, device]/2**20, 2) if device == "cuda" else None)
                if task == "planner":
                    row[device]["correct"] = [r["correct"] for r in measured]
            row["ratio"] = round(row["cpu"]["http_ms"] / row["cuda"]["http_ms"], 2)
            pairs = [(samples[task, batch, "cpu", i], samples[task, batch, "cuda", i])
                     for i in range(1, 4)]
            if task == "planner":
                row["same_outputs"] = all(a["output"] == b["output"] for a, b in pairs)
            else:
                row["max_similarity_delta"] = max(abs(x-y) for a, b in pairs
                    for x, y in zip(a["first_similarity"], b["first_similarity"]))
            rows.append(row)
    return rows


def chart(rows):
    height = 152 + 64*len(rows)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="{height}" '
           f'viewBox="0 0 900 {height}" role="img" aria-labelledby="title desc">',
           '<title id="title">CPU FP32 / GPU FP16 median local HTTP latency</title>',
           '<desc id="desc">Higher ratios mean lower warm GPU latency. Each batch is one request.</desc>',
           '<rect width="100%" height="100%" rx="14" fill="#101832"/>',
           '<g fill="#f5f7ff" font-family="system-ui, sans-serif">',
           '<text x="30" y="43" font-weight="700" font-size="24">Warm HTTP latency ratio</text>',
           '<text x="30" y="73" fill="#bcc8ee" font-size="16">CPU FP32 / GPU FP16 · 3 trials per condition · median</text>']
    scale = 495 / max(r["ratio"] for r in rows)
    for i, row in enumerate(rows):
        y = 115 + i*64
        title, color = ("Qwen", "#6da7ff") if row["task"] == "planner" else ("MiniLM", "#b59aff")
        svg.extend([f'<text x="30" y="{y+6}" font-size="18">{title} · batch {row["batch"]}</text>',
                    f'<rect x="233" y="{y-10}" width="{row["ratio"]*scale:.2f}" height="20" rx="4" fill="{color}"/>',
                    f'<text x="864" y="{y+7}" font-size="21" text-anchor="end" font-weight="700">{row["ratio"]:.2f}×</text>'])
    svg.append(f'<text x="30" y="{height-25}" fill="#bcc8ee" font-size="15">Local notebook · one tool token or a 384-dimensional embedding per input</text>')
    return "\n".join(svg + ["</g>", "</svg>", ""])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input", nargs="?", type=Path, default=DEFAULT)
    parser.add_argument("--svg", type=Path)
    args = parser.parse_args()
    rows = summarize(json.loads(args.input.read_text(encoding="utf-8")))
    print(json.dumps(rows, indent=2, allow_nan=False))
    if args.svg:
        args.svg.write_text(chart(rows), encoding="utf-8")
