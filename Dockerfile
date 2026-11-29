# Pinned by digest so a rebuild can't silently pull a different (or tampered) base image.
# python 3.12.16-slim. Refresh with: docker buildx imagetools inspect python:3.12-slim
FROM python:3.12-slim@sha256:e695ab189fa2d082b1c61c69a6b888a5adeca61ceeccad107b1ed2a125721a9e
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MODEL_CACHE=/srv/models
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Bake the ~90 MB ONNX MiniLM into the image so the server never downloads at runtime.
# Change the model with: docker compose build --build-arg SEMANTIC_MODEL=...
ARG SEMANTIC_MODEL=sentence-transformers/all-MiniLM-L6-v2
ENV SEMANTIC_MODEL=${SEMANTIC_MODEL}
RUN python -c "import os; from fastembed import TextEmbedding; TextEmbedding(os.environ['SEMANTIC_MODEL'], cache_dir=os.environ['MODEL_CACHE'])"
COPY app ./app
COPY static ./static

# Run as an unprivileged user. Code and model stay root-owned (read-only to the app);
# only the mounted data/ folder must be writable: on the host run  sudo chown -R 10001:10001 data
RUN useradd --system --uid 10001 --no-create-home faqbot && chmod -R a+rX /srv/models
USER 10001
# The filesystem is read-only at runtime; give libraries (onnxruntime) a writable scratch home.
ENV HOME=/tmp

# data/ (faq.json + misses.db) is mounted as a volume so you can edit the FAQ without rebuilding.
# --proxy-headers + FORWARDED_ALLOW_IPS: take the visitor IP (for rate limiting) from the reverse proxy's
# X-Forwarded-For. Safe only because port 8000 is never published publicly (see docker-compose.yml).
ENV FORWARDED_ALLOW_IPS=*
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header"]
