"""Seven public fixtures only. No production traffic, login or DB connection."""

import ast
import asyncio
import json
import os
import re
import sys
import time
import urllib.request as http
from datetime import datetime, timezone
from pathlib import Path

root = "https://ghqrh-five-whys-investigator.hf.space"
endpoint = root + "/gradio_api/call/investigate"
codes = ["gateway", "pool", "sql", "demo0", "demo1", "demo2", "demo3"]


def get_result(route):
    if route not in codes:
        raise ValueError(route)
    start = time.perf_counter()
    req = http.Request(
        endpoint,
        headers={"Content-Type": "application/json"},
        data=json.dumps({"data": [route]}).encode(),
    )
    with http.urlopen(req, timeout=30) as res:
        event = json.load(res)["event_id"]
    if not re.fullmatch("[a-f0-9]{32}", event):
        raise ValueError("Invalid event id")
    accepted = time.perf_counter() - start
    with http.urlopen(endpoint + "/" + event, timeout=75) as stream:
        typ = None
        for line in stream:
            if time.perf_counter() - start > 90:
                raise TimeoutError(route)
            if line.startswith(b"event:"):
                typ = line[6:].decode().strip()
            if line.startswith(b"data:") and typ == "error":
                raise RuntimeError(line[5:260])
            if line.startswith(b"data:") and typ == "complete":
                obj = json.loads(line[5:])[0]
                obj["wallSeconds"] = round(time.perf_counter() - start, 3)
                obj["ticketSeconds"] = round(accepted, 3)
                obj["measuredUTC"] = datetime.now(timezone.utc).isoformat()
                return obj
    raise RuntimeError("No final event")


def space_config():
    # Read the pinned menu without importing torch or starting the Space.
    source = Path(__file__).resolve().parent / "gradio-space" / "app.py"
    names = {"MENU", "MODEL", "REV", "WEIGHTS"}
    return {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in ast.parse(source.read_text(encoding="utf-8")).body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id in names
    }


def require(condition, field):
    if not condition:
        raise ValueError(f"Invalid Space recording: {field}")


def trace(steps):
    """Exclude wall-clock measurements and backend-specific request metadata."""
    clean = []
    for step in steps:
        data = dict(step["data"])
        if "model_usage" in data:
            usage = data.pop("model_usage")
            data["model_usage"] = {
                key: usage[key] for key in ("choice", "planner_version", "model")
            }
        item = {**step, "data": data}
        item.pop("ms", None)
        clean.append(item)
    return clean


def compare(saved, computed, field):
    # Python considers True equal to 1, which can hide a malformed citation.
    def encode(value):
        return json.dumps(value, sort_keys=True, allow_nan=False)

    require(encode(saved) == encode(computed), field)


def validate(obj, code):
    from backend.phase import prepare, resolve

    cfg = space_config()
    model = cfg["MODEL"]
    r = obj["result"]
    usage = r["steps"][0]["data"]["model_usage"]
    require(code in codes and obj["route"] == code, "route")
    require(
        obj["device"].startswith("NVIDIA ") and usage["device"] == obj["device"],
        "device",
    )
    require(
        obj["revision"] == cfg["WEIGHTS"] and r["revision"] == cfg["REV"], "revision"
    )
    require(
        r["modelVersion"] == model and usage["backend"] == "transformers", "backend"
    )
    require(r["status"] == "answered" and r["reason"] == "verified", "outcome")
    require(r["modelCalls"] == 1 and r["graph"] == "langgraph+mcp-memory", "graph")
    require(r["validatedCalls"] >= 2 and r["sources"], "evidence")
    require(r["timings"]["inferenceMs"] == usage["elapsed_ms"] > 0, "latency")
    require(usage["completion_tokens"] == 3 and usage["prompt_tokens"] > 0, "tokens")

    # Only replay the model's decision. Never execute recorded tool arguments.
    job = {
        "question": cfg["MENU"][code],
        "service": "전체 서비스",
        "period": "전체 기간",
    }
    plan = prepare(job, model)
    require(plan, "scope")
    grammar = plan["payload"]["grammar"].split("::= ")[1].replace(" ", "")
    require(re.fullmatch(grammar, usage["choice"]), "planner grammar")
    completion = {
        "id": "offline",
        "model": model,
        "choices": [{"finish_reason": "stop", "message": {"content": usage["choice"]}}],
        "usage": {"prompt_tokens": usage["prompt_tokens"], "completion_tokens": 3},
    }
    request = {
        "request": plan,
        "model": model,
        "input": job,
        "response": {"completion": completion, "elapsed": usage["elapsed_ms"]},
    }
    replay = asyncio.run(resolve(request, {}))
    # Compare the checkout's behavior with the archived deployment. The two
    # revisions need not match. A difference needs review, not a fixture rewrite.
    for key in (
        "graph",
        "plannerVersion",
        "model",
        "status",
        "reason",
        "modelCalls",
        "validatedCalls",
        "retrievalRetries",
        "sources",
        "points",
        "summary",
        "evidenceMetrics",
    ):
        compare(r[key], replay[key], key)
    compare(trace(r["steps"]), trace(replay["steps"]), "steps")
    print(code, usage["choice"], r["validatedCalls"], [s["key"] for s in r["sources"]])


if __name__ == "__main__":
    import argparse

    # Recreate the immutable GitHub links in the Space response.
    os.environ["RENDER_GIT_COMMIT"] = space_config()["REV"]
    here = Path(__file__).resolve().parent
    sys.path[:0] = [str(here / "v21"), str(here.parent / "src")]
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--offline", action="store_true", help="replay existing JSON only"
    )
    parser.add_argument("directory", type=Path)
    parser.add_argument("routes", nargs="*")
    args = parser.parse_args()
    for code in args.routes or codes[:1]:
        if code not in codes:
            parser.error("unknown route")
        dest = args.directory / (code + ".json")
        if args.offline:
            validate(json.loads(dest.read_text(encoding="utf-8")), code)
            continue
        args.directory.mkdir(exist_ok=True)
        if dest.exists():
            raise FileExistsError(dest)
        row = get_result(code)
        validate(row, code)
        with dest.open("x", encoding="utf-8") as out:
            json.dump(row, out, ensure_ascii=False, indent=2)
            out.write("\n")
