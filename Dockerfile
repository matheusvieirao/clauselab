# syntax=docker/dockerfile:1
# Multi-stage build: compile the React workspace, then ship a non-root Python image.
FROM node:22-alpine AS frontend
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN groupadd --system clauselab && useradd --system --gid clauselab --create-home --home-dir /home/clauselab clauselab
COPY requirements.lock pyproject.toml ./
RUN python -m pip install --no-cache-dir -r requirements.lock
COPY clauselab ./clauselab
COPY config ./config
COPY data/manifests ./data/manifests
COPY data/samples ./data/samples
COPY README.md LICENSE THIRD_PARTY_NOTICES.md ./
COPY --from=frontend /web/dist ./web/dist
RUN mkdir -p /data && chown -R clauselab:clauselab /app /data
USER clauselab
ENV CLAUSELAB_DB_PATH=/data/clauselab.db CLAUSELAB_DATA_DIR=/app/data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"
CMD ["uvicorn", "clauselab.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
