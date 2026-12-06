# syntax=docker/dockerfile:1

# --- Stage 1: Frontend build (React + Vite + Tailwind) ---
FROM node:20-alpine AS frontend-builder

WORKDIR /frontend

COPY frontend/package*.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build


# --- Stage 2: Runtime (FastAPI + Uvicorn + Static SPA) ---
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DATABASE_PATH=/app/data/quant_terminal.db \
    STATIC_DIR=/app/static \
    ENABLE_LIVE_FEEDS=true \
    LOG_LEVEL=INFO

# Minimal sistem paketleri (curl_cffi / HTTPS sertifikalari)
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python bagimliliklarini kur
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Uygulama kodunu ve derlenmis frontend'i kopyala
COPY backend/ ./
COPY --from=frontend-builder /frontend/dist /app/static

# Root olmayan kullanici ve yalnizca /app/data icin yazma yetkisi (/app/app ve /app/static root:root salt-okunur)
RUN groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser --home-dir /app --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app/data

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).status == 200 else 1)"

# Tek worker zorunludur: in-memory MarketStore/Binance WS durumu ve 384m RAM siniri
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
