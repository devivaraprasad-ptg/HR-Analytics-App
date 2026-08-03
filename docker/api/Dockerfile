# HR Analytics — Phase 5 API image
# Build from repo root (hr_project/HR):
#   docker build -f docker/api/Dockerfile -t hr-analytics-api:latest .

FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PHASE5_API_PORT=8001

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps first for better layer caching
COPY pyproject.toml ./
COPY hr_common ./hr_common
COPY phase3 ./phase3
COPY phase4a ./phase4a
COPY phase4b ./phase4b
COPY phase5 ./phase5
COPY schemas ./schemas

RUN pip install --upgrade pip \
    && pip install -e . \
    && pip install -r phase5/requirements.txt

EXPOSE 8001

HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
  CMD curl -fsS "http://127.0.0.1:${PHASE5_API_PORT}/api/health" || exit 1

CMD ["sh", "-c", "uvicorn phase5.api.main:app --host 0.0.0.0 --port ${PHASE5_API_PORT:-8001}"]
