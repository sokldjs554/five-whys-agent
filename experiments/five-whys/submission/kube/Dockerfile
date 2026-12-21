# Build with an allowlisted context prepared by images.sh. For a private lab only.
FROM node:24-bookworm-slim AS api
WORKDIR /srv
COPY schema schema/
COPY site site/
COPY api.mjs kube/
USER 10001
CMD ["node", "kube/api.mjs"]

FROM python:3.12-slim-bookworm AS worker
WORKDIR /srv
COPY runner.lock .
RUN python -m pip install --no-cache-dir -r runner.lock
COPY src src/
COPY backend backend/
COPY worker.py .
ENV PYTHONPATH=/srv/src PYTHONDONTWRITEBYTECODE=1 NO_PROXY=*
USER 10001
CMD ["python","-u","worker.py"]

FROM debian:bookworm-slim AS model
RUN apt-get update && apt-get install -y --no-install-recommends libssl3 libgomp1 libstdc++6
WORKDIR /srv
COPY llama llama/
COPY weights.gguf .
ENV LD_LIBRARY_PATH=/srv/llama
USER 10001
CMD ["llama/llama-server","-m","weights.gguf","--host","0.0.0.0","--port","9091","-a","qwen2.5-0.5b-instruct","-t","1","-np","2","-c","3072","--no-webui","--no-repack","--no-warmup"]
