import importlib.util
from pathlib import Path

import pytest
from fivewhys.desk.jobs import JobStore

spec = importlib.util.spec_from_file_location(
    "measure_pilot", Path(__file__).resolve().parents[1] / "scripts/measure_pilot.py"
)
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


def test_pilot_denominators_include_rejected_attempts_and_unfinished_jobs(tmp_path):
    db, log = tmp_path / "jobs.db", tmp_path / "access.log"
    store = JobStore(db)
    store.initialize()
    log.write_text("")
    assert pilot.summarize(db, [log], 10, 20)["completion_ms_p95"] is None
    states = [("completed", 13, 14), ("withheld", 12, 17), ("failed", 12, 19),
              ("running", 15, None), ("queued", None, None)]
    with store.connect() as cx:
        for idx, (state, started, finished) in enumerate(states):
            cx.execute("INSERT INTO desk_jobs (id, question, engine, status, created_at, started_at, "
                       "finished_at) VALUES (?, 'q', 'rules', ?, 11, ?, ?)", (idx, state, started, finished))
    rows = ['"POST /desk/jobs HTTP/1.1" 202'] * 5 + [
        '"POST /desk/jobs?tag=x HTTP/1.1" 429', '"POST /desk/jobs HTTP/1.1" 422',
        '"POST /desk/jobs/abc/messages HTTP/1.1" 201', '"GET /desk/jobs/abc HTTP/1.1" 200']
    log.write_text("".join(f"INFO: 127.0.0.1:1 - {row} Response\n" for row in rows))
    data = pilot.summarize(db, [log], 10, 20)
    assert (data["result_jobs_per_second"], data["accepted_fraction"], data["http_429_fraction"]) == (.2, 5/7, 1/7)
    assert (data["completion_ms_p95"], data["queue_wait_ms_p95"]) == (6000, 4000)
    assert (data["result_jobs"], data["started_jobs"]) == (2, 4)
    with pytest.raises(ValueError, match="window"):
        pilot.summarize(db, [log], 12, 20)
    log.write_text("")
    with pytest.raises(ValueError, match="coverage"):
        pilot.summarize(db, [log], 10, 20)
