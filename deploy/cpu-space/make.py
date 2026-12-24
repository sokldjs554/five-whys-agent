"""Build a one-file HF Space. No credentials, D1 bindings or callbacks."""
from pathlib import Path
base=Path(__file__).parent
def embed(name):
    return "COPY <<'END' /app/"+name+"\n"+(base/name).read_text().rstrip()+"\nEND\n"
content = """# syntax=docker/dockerfile:1
FROM python:3.12-slim-trixie
ENV RENDER_GIT_COMMIT=11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb \\
    PYTHONPATH=/app/deploy/v21:/app/src QWEN_SIZE=0.5 OPENBLAS_NUM_THREADS=1 \\
    QWEN_HOME=/app/runtime BIND=0.0.0.0 PORT=7860 HOME=/home/agent \\
    STREAM_URL=unix:///tmp/local.sock PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends bash curl libgomp1 redis-server ca-certificates && \\
    useradd --uid 1000 --create-home agent && mkdir /app && chown agent /app
WORKDIR /app
RUN curl -fsSL --retry 3 "https://codeload.github.com/sokldjs554/five-whys-agent/tar.gz/$RENDER_GIT_COMMIT" -o /tmp/fw.tgz && \\
    tar xzf /tmp/fw.tgz --strip-components=1 && bash deploy/v21/build.sh && \\
    chmod -R a+rX /app && chown -R agent /app/runtime/prefix
""" + embed('cpu.py')+embed('menu.json')+"""USER 1000
EXPOSE 7860
CMD ["bash","-ec","redis-server --port 0 --dir /tmp --unixsocket /tmp/local.sock --unixsocketperm 700 --save '' --appendonly no --daemonize yes --pidfile /tmp/redis.pid && exec python cpu.py"]
"""
(base/'Dockerfile').write_text(content)
