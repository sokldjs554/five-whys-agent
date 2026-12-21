FROM node:24-bookworm-slim AS api
WORKDIR /srv/scale/ha
COPY package*.json ./
RUN npm ci --ignore-scripts --no-fund --no-audit
COPY gateway.mjs .
COPY worker-js /srv/experiments/five-whys/submission/site/worker/
USER 10001
CMD ["node","gateway.mjs"]

FROM python:3.12-slim-bookworm AS worker
WORKDIR /srv
COPY runner.lock .
RUN pip install --no-cache-dir -r runner.lock redis==6.4.0
COPY backend runner/backend/
COPY vendor runner/vendor/
COPY consumer.py .
ENV BASE=/srv PYTHONDONTWRITEBYTECODE=1 NO_PROXY=*
USER 10001
CMD ["python","-u","consumer.py"]

FROM ubuntu:24.04 AS model
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libcurl4t64 libssl3t64 && apt-get clean
WORKDIR /srv
COPY llama-b7757 llama/
COPY weights.gguf .
ENV LD_LIBRARY_PATH=/srv/llama
USER 10001
CMD ["llama/llama-server","-m","weights.gguf","--host","0.0.0.0","--port","9091","-a","qwen2.5-0.5b-instruct","-t","1","-tb","1","-np","2","-c","3072","--cont-batching","--no-webui","--no-repack","--no-warmup"]
