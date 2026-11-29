# syntax=docker/dockerfile:1
# Image produksi "Planner Pencahayaan SNI" (FastAPI + Vite/React) untuk Render.
# Frontend di-build di stage 1 (Node), backend Python + hasil build disatukan di stage 2.
# Target runtime: 1 worker uvicorn (lihat start.py) agar aman di RAM 512 MB.

########################################################################
# Stage 1 - build frontend
########################################################################
FROM node:22-alpine AS frontend

WORKDIR /app/frontend

# Manifest dulu supaya layer cache npm tidak batal saat source berubah.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

# Source frontend (frontend/dist diabaikan lewat .dockerignore, jadi selalu build ulang).
COPY frontend/ ./

# Frontend memanggil API same-origin; default kosong = pakai origin halaman.
# Jangan set GITHUB_PAGES di sini: base path harus "/" untuk deployment Docker.
ARG VITE_API_BASE=""
ENV VITE_API_BASE=${VITE_API_BASE}
RUN npm run build

########################################################################
# Stage 2 - runtime backend + static frontend
########################################################################
FROM python:3.12-slim AS runtime

# PORT dibaca start.py; MPLBACKEND=Agg wajib karena image tidak punya display.
# CORS_ALLOW_ALL=1 dibaca app.main agar frontend dari domain Render diizinkan.
ENV PORT=10000 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MPLBACKEND=Agg \
    CORS_ALLOW_ALL=1 \
    LOCAL_ONLY=0 \
    PYTHONPATH=/app/backend \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt /app/requirements.txt

# libgomp1: runtime OpenMP untuk numpy/scipy.
# fonts-dejavu-core: agar matplotlib/reportlab tidak gagal saat merender teks.
# gcc hanya untuk berjaga bila ada paket tanpa wheel, lalu dibuang di layer yang sama.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        gcc \
        libgomp1 \
        fonts-dejavu-core \
    && pip install --no-cache-dir -r /app/requirements.txt \
    && apt-get purge -y --auto-remove gcc \
    && rm -rf /var/lib/apt/lists/* /root/.cache/pip

# Backend + data (lamps.csv, standards.json, tariffs.json) dan entry point.
COPY backend/ /app/backend/
COPY start.py /app/start.py

# Hasil build frontend dari stage 1.
COPY --from=frontend /app/frontend/dist /app/frontend/dist

EXPOSE 10000

# start.py: sys.path.insert(backend), baca PORT, bind 0.0.0.0, 1 worker.
CMD ["python", "start.py"]
