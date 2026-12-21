"""Local Qwen + stdio MCP + MiniLM smoke test. Only child processes are stopped."""
import asyncio
from contextlib import contextmanager
from importlib.metadata import version
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from fivewhys.desk.engine import investigate
from fivewhys.desk.local_model import LocalPlanner


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def running(args, endpoint, log):
    with log.open("wb") as out:
        proc = subprocess.Popen(args, stdout=out, stderr=subprocess.STDOUT)
        try:
            for _ in range(300):
                if proc.poll() is not None:
                    raise RuntimeError(log.read_text()[-600:])
                try:
                    with urlopen(endpoint, timeout=1) as reply:
                        if reply.status == 200:
                            break
                except OSError:
                    pass
                time.sleep(.2)
            else:
                raise TimeoutError(endpoint)
            yield
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


async def check(tmp):
    host = "http://127.0.0.1:"
    home = Path(os.environ["QWEN_HOME"])
    q = str(port())
    model = "qwen2.5-0.5b-instruct"
    planner = LocalPlanner(url=host + q + "/v1/chat/completions", model=model)
    cmd = [str(home / "llama-b7757/llama-server"), "-m", str(home / "weights.gguf"),
           "-a", model, "--host", "127.0.0.1", "--port", q, "-t", "2", "-c", "2048", "-np", "1"]
    results = []
    question = "주문 서비스의 DB 연결 풀 오류와 관련된 배포를 조사해 줘"

    async def run(label, text, reason):
        start = time.monotonic()
        r = await investigate(text, planner=planner, timeout_seconds=75)
        row = dict(label=label, question=text, expected=reason, elapsed_ms=round((time.monotonic()-start)*1000, 2),
                   trace={k:r[k] for k in ("engine","status","reason","model_calls","plan","retry_count","answer")},
                   ids=[c["id"] for c in r["citations"]],
                   tools=[[s["tool"], s["status"], len(s["output"])] for s in r["steps"]])
        print(label, r["status"], r["reason"], row["ids"], file=sys.stderr, flush=True)
        results.append(row)

    with running(cmd, host + q + "/health", tmp / "model.log"):
        enc = str(port())
        os.environ["DESK_ENCODER_PORT"] = enc
        os.environ["DESK_EMBEDDING_URL"] = host + enc + "/embeddings"
        for phase in ("before", "outage", "after"):
            if phase == "outage":
                await run(phase, question, "tool_error")
                continue
            log = tmp / (phase + ".log")
            with running(["bash", "scripts/serve_desk_embeddings.sh"], host+enc+"/openapi.json", log):
                await run(phase, question, "verified")
                if phase == "before":
                    await run("compare", "커넥션 풀 고갈 보고서와 캐시 스탬피드 보고서의 근본 원인을 비교해 줘.", "verified")
                    await run("scope", "내일 날씨가 어때?", "out_of_scope")
                results[-1 if phase=="after" else 0]["phase_embedding_http_200"] = log.read_text().count("POST /embeddings HTTP/1.1\" 200")
    data = dict(model=model, planner=planner.version, encoder_revision="e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
                versions={k:version(k) for k in ("langgraph","mcp","onnxruntime","tokenizers","numpy")}, cases=results)
    print(json.dumps(data, ensure_ascii=False, indent=2))
    for row in results:
        trace = row["trace"]
        assert trace["reason"] == row["expected"]
        if row["expected"] == "verified":
            assert trace["status"] == "answered" and trace["model_calls"] == 1 and row["ids"]
            assert all(s[1]=="ok" for s in row["tools"])
        else:
            assert trace["status"] == "withheld" and not row["ids"] and not trace["model_calls"]
    assert results[0]["ids"] == results[-1]["ids"]
    assert all(results[i]["phase_embedding_http_200"] > 0 for i in (0, -1))
    assert len({c.split(":")[1] for c in results[1]["ids"] if c.startswith("doc:")}) == 2


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(check(Path(tmp)))
