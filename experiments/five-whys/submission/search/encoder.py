"""Single-core option for the pinned MiniLM service. Weights and pooling are unchanged."""
from contextlib import asynccontextmanager
import os
from pathlib import Path
from fastapi import FastAPI
from tokenizers import Tokenizer
import onnxruntime as ort
from fivewhys.desk.embedding_service import app

@asynccontextmanager
async def efficient_lifespan(api: FastAPI):
    path=Path(os.environ["DESK_ENCODER_DIR"])
    tokenizer=Tokenizer.from_file(str(path/"tokenizer.json"))
    tokenizer.enable_truncation(max_length=128)
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"),pad_token="<pad>")
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=1
    opts.add_session_config_entry("session.intra_op.allow_spinning","0")
    session=ort.InferenceSession(str(path/"encoder.onnx"),sess_options=opts,providers=["CPUExecutionProvider"])
    api.state.encoder=tokenizer,session
    yield

app.router.lifespan_context=efficient_lifespan
