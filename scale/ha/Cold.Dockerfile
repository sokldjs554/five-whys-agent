FROM python:3.12-slim-bookworm
WORKDIR /lab
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libcurl4 && apt-get clean
COPY runner.lock .
RUN pip install --no-cache-dir -r runner.lock
COPY base base/
COPY adapter adapter/
COPY cold.py .
COPY runtime runtime/
ENV BASE=/lab/base QWEN_HOME=/lab/runtime QWEN_SIZE=0.5 INFERENCE_SLOTS=2 NO_PROXY=* PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 LD_LIBRARY_PATH=/lab/runtime/llama-b7757
RUN PYTHONPATH=/lab/base/runner:/lab/base/runner/vendor/fivewhys-agent/src python -m backend.build_prefix && chmod -R a+rX /lab
USER 10001
