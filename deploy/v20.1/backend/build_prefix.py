"""Render build step. Create a static prompt prefix without accessing the job queue."""

import hashlib
from backend import hosted as h


def build():
    h.PREFIX_DIR.mkdir(parents=True, exist_ok=True)
    try:
        h.ensure_model(build_prefix=True)
        h.send(
            h.MODEL_ORIGIN + "/v1/chat/completions",
            {
                "model": h.MODEL,
                "messages": [
                    {"role": "system", "content": h.INSTRUCTION},
                    {"role": "user", "content": " "},
                ],
                "max_tokens": 1,
                "temperature": 0,
                "id_slot": 0,
            },
            timeout=60,
        )
        saved = h.send(h.MODEL_ORIGIN + "/slots/0?action=save", {"filename": h.PREFIX})
        if not saved.get("n_saved") or not (h.PREFIX_DIR / h.PREFIX).is_file():
            raise RuntimeError("No prefix written")
        path = h.PREFIX_DIR / h.PREFIX
        path.with_suffix(".sha256").write_text(
            hashlib.sha256(path.read_bytes()).hexdigest()
        )
        if not h.valid_prefix():
            raise RuntimeError("Invalid prefix")
        print("Static menu KV tokens", saved["n_saved"])
    finally:
        h.shutdown()


if __name__ == "__main__":
    build()
