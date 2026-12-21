"""Check a local CPU server or a public ZeroGPU Space. No automatic retries."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent


def check(client, cases, public, output=None):
    results = []
    for index, question in cases:
        start = datetime.now(timezone.utc).isoformat()
        t = time.monotonic()
        entry = dict(case=index, utc=start)
        try:
            row = client.submit(question, api_name="/route").result(timeout=132)
            entry["elapsed_ms"] = round((time.monotonic()-t)*1000, 2)
            device = row["device"]
            if not (device.startswith("NVIDIA") if public else device == "CPU"):
                raise ValueError("unexpected device")
            if not math.isfinite(row["model_pair_ms"]) or row["model_pair_ms"] <= 0:
                raise ValueError("invalid model timing")
            if row["selected"] not in ("로그 조회", "변경 이력", "과거 보고서"):
                raise ValueError("invalid tool")
            entry["result"] = row
            results.append(row)
        except Exception as error:
            # Don't copy arbitrary upstream messages or credentials into output.
            entry["error"] = ("quota" if "exceeded your ZeroGPU" in str(error)
                              else type(error).__name__)
            raise
        finally:
            if output is not None:
                print(json.dumps(entry, ensure_ascii=False), file=output, flush=True)
    return results


def main():
    from gradio_client import Client
    parser = argparse.ArgumentParser()
    parser.add_argument("space", nargs="?", help="owner/space or public Space URL")
    parser.add_argument("--case", type=int, choices=range(1,5), help="run only this example")
    parser.add_argument("--output", type=Path, help="write incremental JSONL to a new file")
    args = parser.parse_args()
    questions = json.loads((ROOT/"../v22/results/cpu.json").read_text(encoding="utf-8"))["questions"]
    cases = [(i,q) for i,q in enumerate(questions,1) if args.case in (None,i)]
    output = args.output.open("x", encoding="utf-8") if args.output else None
    local = None
    try:
        if not args.space:
            os.environ["FW_SPACE_CPU"] = "1"
            sys.path.insert(0, str(ROOT/"space"))
            from app import demo
            local = demo.queue(max_size=8, default_concurrency_limit=1)
            local.launch(prevent_thread_lock=True, share=False, server_name="127.0.0.1",
                         server_port=17873, quiet=True)
        client = Client(args.space or "http://127.0.0.1:17873/", verbose=False,
                        download_files=False, httpx_kwargs={"timeout":115})
        results = check(client, cases, bool(args.space), output)
        print(json.dumps(results, ensure_ascii=False, indent=2))
    finally:
        if output is not None:
            output.close()
        if local is not None:
            local.close()


if __name__ == "__main__":
    main()
