# ─────────────────────────────────────────────────────────────────────────────
# backend-api Dockerfile – FastAPI service (CPU inference).
# Build context: backend-api/. Run via docker compose (see project root).
# ─────────────────────────────────────────────────────────────────────────────

# ── Stage 1: builder ──────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libglib2.0-0 \
        libgl1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
# CPU-only torch first: the default PyPI wheel bundles CUDA and is several GB larger
RUN pip install --upgrade pip \
 && pip install --prefix=/install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu torch torchvision \
 && PYTHONPATH=/install/lib/python3.11/site-packages \
    pip install --prefix=/install --no-cache-dir -r requirements.txt


# ── Stage 2: runtime ──────────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

RUN useradd --create-home --shell /bin/bash apiuser
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
        libglib2.0-0 \
        libgl1 \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /install /usr/local
COPY --chown=apiuser:apiuser . .

# Model caches live in named volumes; create them here so the volumes inherit apiuser ownership
RUN mkdir -p /home/apiuser/.insightface /home/apiuser/.cache/huggingface \
 && chown -R apiuser:apiuser /home/apiuser

USER apiuser

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=300s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
