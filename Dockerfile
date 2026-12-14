# syntax=docker/dockerfile:1

# FinCore: official API, web interface (/app/) and Swagger (/docs).
# Production image: only requirements.txt, no test dependencies.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FINCORE_DATABASE_PATH=/data/fincore.db

WORKDIR /srv/fincore

# Unprivileged user. It owns only the data directory; the code stays
# read-only for it.
RUN groupadd --system --gid 10001 fincore \
    && useradd --system --uid 10001 --gid fincore \
        --no-create-home --shell /usr/sbin/nologin fincore \
    && mkdir /data \
    && chown fincore:fincore /data

COPY requirements.txt .
RUN pip install --requirement requirements.txt

COPY app/ app/
COPY frontend/ frontend/

USER fincore

# SQLite database (and its journal) live here.
VOLUME ["/data"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
