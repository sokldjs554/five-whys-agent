"""On-demand bounded Render worker. The public port accepts no incident data."""

import time
MODULE_START = time.perf_counter()
PROCESS_WALL = time.time()
import atexit
import asyncio
import contextlib
import uuid
from backend.questions import excluded

BOOT = uuid.uuid4().hex
import hashlib
import hmac
import json
import os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import subprocess
import signal
import threading
import time
from urllib.request import Request, urlopen
from backend.phase import prepare, resolve, INSTRUCTION

BASE = "https://five-whys-ai.ykh13571.chatgpt.site/api/worker/"
MODEL = "qwen2.5-" + os.environ.get("QWEN_SIZE", "0.5") + "b-instruct"
RUNTIME = Path(os.environ.get("QWEN_HOME", "runtime"))
KEY = os.environ.pop("FIVEWHYS_WORKER_KEY", "")
WAKE = hashlib.sha256(("wake:" + KEY).encode()).hexdigest()
trigger = threading.Event()


def send(url, data, timeout=15, headers=None):
    req = Request(
        url,
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    with urlopen(req, timeout=timeout) as res:
        return json.load(res)


def queue(path, data):
    return send(BASE + path, data, headers={"X-Worker-Key": KEY})


MODEL_PORT = int(os.getenv("LOCAL_QWEN_PORT", "18083"))
MODEL_ORIGIN = f"http://127.0.0.1:{MODEL_PORT}"
server = None
SLOTS = 1  # one Qwen slot and one local SQLite claimant per free instance
model_lock = threading.RLock()
mcp_lock = threading.Lock()
wakes = {}
wake_lock = threading.Lock()


def ms(start):
    return round((time.perf_counter() - start) * 1000, 2)


def shutdown():
    global server
    if server is None:
        return
    if server.poll() is None:
        server.terminate()
        try:
            server.wait(timeout=4)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
    server = None


atexit.register(shutdown)


# Built from the public tool menu alone, never from a job. Only this build tool
# writes a slot. The running worker may restore it, but cannot be asked to save.
PREFIX_DIR = RUNTIME / "prefix"
PREFIX = (
    "tools-"
    + hashlib.sha256((MODEL + "|b7757|" + INSTRUCTION).encode()).hexdigest()[:20]
    + ".bin"
)
prefix_enabled = False


def valid_prefix():
    try:
        path = PREFIX_DIR / PREFIX
        if not 0 < path.stat().st_size < 4_000_000:
            return False
        return (
            hashlib.sha256(path.read_bytes()).hexdigest()
            == path.with_suffix(".sha256").read_text().strip()
        )
    except (OSError, UnicodeError):
        return False


boot = {}
cold = {}
generation_served = False
def prepare_engine():
    """Once per worker start, never hits a public endpoint or issues a dummy generation."""
    with model_lock:
        try:
            ensure_model()
        except Exception as exc:
            print("Initial load deferred", type(exc).__name__, flush=True)

def watch_engine(proc, started, measurements):
    # Read only milestone names. Never forward model logs or prompts.
    marks = ((b"load_tensors: loading", "tensorStartMs"),
             (b"llama_context: constructing", "contextStartMs"),
             (b"model loaded", "loadedMs"))
    for line in proc.stderr:
        for tag, field in marks:
            if tag in line and field not in measurements:
                measurements[field] = ms(started)

def ensure_model(*, build_prefix=False):
    global generation_served
    global server, prefix_enabled
    if server is not None and server.poll() is None:
        return False
    started = time.perf_counter()
    generation_served = False
    cold.clear()
    cold["engineStartMs"] = ms(MODULE_START)
    url = MODEL_ORIGIN
    args = [
        str(RUNTIME / "llama-b7757/llama-server"),
        "-m",
        str(RUNTIME / "weights.gguf"),
        "-a",
        MODEL,
        "--host",
        "127.0.0.1",
        "--port",
        str(MODEL_PORT),
        "-t",
        "1",
        "-c",
        str(1536 * SLOTS),
        "-np",
        str(SLOTS),
        "-b",
        "64",
        "-ub",
        "32",
        "--no-warmup",
        "--mmap",
        "--no-direct-io",
        "--no-repack",
        "--cache-ram",
        "0",
        "--no-webui",
        "--threads-http",
        str(SLOTS),
        "-ctk",
        "q8_0",
    ]
    prefix_enabled = False
    can_restore = not build_prefix and valid_prefix()
    if build_prefix or can_restore:
        args.extend(["--slot-save-path", str(PREFIX_DIR.resolve())])
    server = subprocess.Popen(
        args,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        env={
            k: v
            for k, v in os.environ.items()
            if k in ("PATH", "LANG", "LD_LIBRARY_PATH", "HOME")
        },
    )
    try:
        threading.Thread(target=watch_engine, args=(server, started, cold), daemon=True).start()
        limit = time.monotonic() + 65
        while time.monotonic() < limit:
            if server.poll() is not None:
                raise RuntimeError("Model unavailable")
            try:
                with urlopen(url + "/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(0.08)
        else:
            raise TimeoutError("Model startup")
        cold["healthyMs"] = ms(started)
        if can_restore and not build_prefix:
            try:
                for index in range(SLOTS):
                    restored = send(
                        f"{url}/slots/{index}?action=restore",
                        {"filename": PREFIX},
                        timeout=2,
                    )
                    if not restored.get("n_restored"):
                        raise ValueError("empty prefix")
                prefix_enabled = True
            except (OSError, ValueError):
                print("Static prefix unavailable, evaluating full prompt", flush=True)
        cold["engineMs"] = ms(started)
        cold["prefixMs"] = round(cold["engineMs"] - cold["healthyMs"], 2)
        return True
    except BaseException:
        shutdown()
        raise


def run(job, report, timings=None):
    global generation_served
    if timings is None:
        timings = {}
    timings.update(
        modelInitMs=0,
        inferenceMs=0,
        mcpInitMs=0,
        mcpConnectMs=0,
        searchMs=0,
        verifyMs=0,
    )
    t = time.perf_counter()
    if excluded(job["question"]):
        return dict(
            status="held",
            reason="out_of_scope",
            model="범위 확인",
            modelCalls=0,
            summary="현재 조사 자료로는 확인할 수 없습니다.",
            advice="주문 장애의 원인, 배포 영향 또는 과거 보고서를 질문해 주세요.",
            points=[],
            steps=[],
            sources=[],
        )
    timings["stage"] = "prepare"
    report("질문 접수", "조사 범위와 도구 목록 확인 중")
    if server is None or server.poll() is not None or not cold.get("engineMs"):
        report("Qwen 모델 준비 중", "모델 상태와 정적 프롬프트 확인 중")
    plan = prepare(job, MODEL)
    timings["prepareMs"] = ms(t)
    answer = None
    if plan:
        t = time.perf_counter()
        try:
            timings["stage"] = "model_init"
            with model_lock:
                timings["initWaitMs"] = ms(t)
                t = time.perf_counter()
                ensure_model()
                fresh = not generation_served
                generation_served = True
                current_server = server
        except Exception:
            timings["modelInitMs"] = ms(t)
            raise
        timings["modelInitMs"] = cold.get("engineMs", 0) if fresh else 0
        timings["modelReused"] = not fresh
        timings["engineBoot"] = cold.copy()
        report(
            "모델 준비 완료",
            "기존 Qwen 프로세스 재사용" if not fresh else "Qwen 초기화 완료",
        )
        timings["stage"] = "inference"
        started = time.perf_counter()
        timings["attempted"] = True
        try:
            completion = send(
                MODEL_ORIGIN + "/v1/chat/completions", plan["payload"], timeout=90
            )
        except Exception:
            timings["inferenceMs"] = ms(started)
            with model_lock:
                if server is current_server:
                    shutdown()
            raise
        timings["inferenceMs"] = ms(started)
        stats = completion.get("timings", {})
        timings.update(
            prefixReady=prefix_enabled,
            promptMs=stats.get("prompt_ms"),
            decodeMs=stats.get("predicted_ms"),
            promptEvaluated=stats.get("prompt_n"),
            promptReused=stats.get("cache_n"),
        )
        answer = dict(completion=completion, elapsed=timings["inferenceMs"])
        report("Qwen 조사 계획 수립", MODEL + " · 검색어 및 도구 순서 선택")
    request = dict(
        request=plan,
        model=MODEL,
        response=answer,
        input={k: job[k] for k in ("question", "service", "period")},
    )
    timings["stage"] = "retrieval"
    t = time.perf_counter()
    with mcp_lock:
        timings["mcpWaitMs"] = ms(t)
        result = asyncio.run(resolve(request, timings, report))
    timings["stage"] = "complete"
    if result.get("reason") in ("model_error", "timeout", "tool_error"):
        result.update(status="failed", advice="잠시 후 다시 조사해 주세요.")
    result["timings"] = timings
    from backend.review import assess
    if job.get("review") and result["status"] == "answered":
        report("AI 초안 검토", "첫 인용과 해당 근거를 Qwen으로 대조 중")
        assess(result, lambda payload: send(MODEL_ORIGIN + "/v1/chat/completions", payload, timeout=60), MODEL)
    return result


def take(reason):
    t = time.perf_counter()
    job = queue("claim", {"boot": BOOT, "version": "V21", "slots": SLOTS}).get("job")
    if job:
        job["claimMs"] = ms(t)
        job["trigger"] = reason
        with wake_lock:
            if job["id"] in wakes:
                job["wakeAt"] = wakes.pop(job["id"])
    return job


def process(job):
    from backend.dispatch import Reservation
    res = Reservation(job)
    try:
        if not res.start():
            return
    except Exception as exc:
        print("Admission rejected", type(exc).__name__, flush=True)
        # Leave the durable D1 lease for bounded recovery, never overwrite an owner.
        return
    ref = {k: job[k] for k in ("id", "lease")}
    steps = []
    started = time.perf_counter()
    timings = {k: job[k] for k in ("claimMs", "trigger", "wakeAt") if k in job}

    if job.get("claimed") and job.get("created"):
        timings["queueMs"] = max(0, round(1000 * (job["claimed"] - job["created"])))
        if "wakeAt" in timings:
            timings["wakeLagMs"] = max(
                0, round(1000 * (timings.pop("wakeAt") - job["created"]))
            )

    timings["workerBoot"] = boot.copy()
    timings["sinceImportMs"] = ms(MODULE_START)
    if job.get("created") and job.get("trigger") == "startup":
        timings["preImportLagMs"] = round((PROCESS_WALL - job["created"]) * 1000)
    pending = threading.Event()
    closed = threading.Event()

    def send_progress():
        # Coalesce short retrieval events. A slow network must not serialize inference.
        while pending.wait(150) and not closed.is_set():
            pending.clear()
            t = time.perf_counter()
            with contextlib.suppress(Exception):
                queue("progress", {**ref, "steps": steps.copy()})
            if not closed.is_set():
                timings["progressMs"] = round(timings.get("progressMs", 0) + ms(t), 2)

    def report(title, detail):
        steps.append(dict(title=title, detail=detail))
        pending.set()

    threading.Thread(target=send_progress, daemon=True).start()

    try:
        result = run(job, report, timings)
    except Exception as exc:
        print("Processing error", type(exc).__name__, flush=True)
        result = dict(
            status="failed",
            reason="timeout"
            if isinstance(exc, TimeoutError)
            else {"model_init": "model_init", "inference": "model_error"}.get(
                timings.get("stage"), "tool_error"
            ),
            modelCalls=int(timings.get("attempted", False)),
            model=MODEL,
            points=[],
            sources=[],
            steps=steps,
            summary="조사를 완료할 수 없습니다.",
            advice="잠시 후 다시 조사해 주세요.",
        )
    finally:
        closed.set()
        pending.set()
    result.update(
        modelVersion=MODEL if result.get("modelCalls") else None, runnerVersion="V21"
    )
    timings.update(admission="fastapi-sqlite", dispatch=res.state, reclaimed=res.recovery)
    if result.get("steps") and result["steps"][-1].get("tool") == "verify":
        step = result["steps"][-1]
        step["data"]["validation"] = {
            "graph":result.get("graph"), "retrievalRetries":result.get("retrievalRetries"),
            "validatedCalls":result.get("validatedCalls"), "logs":result.get("evidenceMetrics"),
            "admission":timings["admission"], "dispatch":res.state, "reclaimed":res.recovery,
            "draftReview":result.get("selfCheck")}
        step["detail"] += " · MCP 검증 " + str(result.get("validatedCalls",0)) + "건 · 재검색 " + str(result.get("retrievalRetries",0)) + "회"
        check = result.get("selfCheck")
        if check:
            step["detail"] += " · AI 초안 검토 " + ("판단 보류" if check.get("unavailable") else check["reason"])
    timings["workerMs"] = ms(started)
    result["timings"] = timings
    for pause in (0, 2, 5):
        time.sleep(pause)
        try:
            queue("complete", {**ref, "result": result})
            # Commit only after the authoritative D1 lease has accepted this result.
            try:
                if not res.end(result["status"]):
                    print("Stale completion fenced", flush=True)
            except Exception as exc:
                print("Stream acknowledgement failed", type(exc).__name__, flush=True)
            print(
                "Investigation finished",
                result["status"],
                result.get("modelCalls", 0),
                flush=True,
            )
            return
        except Exception as exc:
            print("Completion not acknowledged", type(exc).__name__, flush=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path not in ("/", "/health"):
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"ready": True, "model": MODEL, "worker": "V21", "brokerAtBoot":stream_ready, "source":os.getenv("RENDER_GIT_COMMIT","local")}).encode())

    def do_POST(self):
        if self.path != "/wake" or not hmac.compare_digest(
            self.headers.get("X-Wake", ""), WAKE
        ):
            return self.send_error(403)
        key = self.headers.get("X-Job")
        if key and len(key) == 32:
            with wake_lock:
                if len(wakes) >= 32:
                    wakes.pop(next(iter(wakes)))
                wakes.setdefault(key, time.time())
        trigger.set()
        self.send_response(202)
        self.end_headers()


def raise_exit():
    raise SystemExit(0)


def heartbeat():
    while True:
        time.sleep(25)
        with contextlib.suppress(Exception):
            queue("pulse", {"boot": BOOT, "version": "V21", "slots": SLOTS})


def main():
    if not KEY or not (RUNTIME / "weights.gguf").is_file():
        raise SystemExit("Runner configuration missing")
    from backend.dispatch import broker
    global stream_ready
    try:
        stream_ready = bool(broker().ping())
    except Exception as exc:
        stream_ready = False
        print("Broker offline at startup",type(exc).__name__,flush=True)
    server = ThreadingHTTPServer(("0.0.0.0", int(os.environ["PORT"])), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=heartbeat, daemon=True).start()
    boot["listeningMs"] = ms(MODULE_START)
    threading.Thread(target=prepare_engine, daemon=True).start()
    print("Ready", MODEL, flush=True)
    signal.signal(signal.SIGTERM, lambda *_: raise_exit())
    slots = threading.BoundedSemaphore(SLOTS)

    def handle(job):
        try:
            process(job)
        finally:
            slots.release()
            trigger.set()

    trigger.set()
    startup = True
    while True:
        notified = trigger.wait(6)
        trigger.clear()
        try:
            reason = "startup" if startup else ("wake" if notified else "poll")
            startup = False
            while slots.acquire(blocking=False):
                try:
                    job = take(reason)
                    if not job:
                        slots.release()
                        break
                    threading.Thread(target=handle, args=(job,), daemon=True).start()
                except BaseException:
                    slots.release()
                    raise
                reason = "drain"
        except Exception as exc:
            print("Queue unavailable", type(exc).__name__, flush=True)
            time.sleep(3)
            trigger.set()


boot["moduleMs"] = ms(MODULE_START)

if __name__ == "__main__":
    main()
