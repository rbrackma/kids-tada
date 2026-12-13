FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml .
COPY app/ ./app/

RUN pip install --no-cache-dir .

# Points config.py at the bind-mounted .env file (see compose.yml) — pydantic-settings
# only picks up the dynamic CHILD_N_* fields by reading a real file, not from the
# process environment alone.
ENV KIDS_TADA_ENV_FILE=/app/.env

# glibc gives each busy thread its own memory pool ("arena"), and with a dozen threads
# (scheduler + FastAPI workers) Python's resident memory grows far past what it uses: the
# backend sat at ~185 MiB of real memory with a 1.5 MB database. Two pools is the usual cure
# for threaded Python services; behaviour doesn't change. Only the backend gets it, so the
# other Python modules stay an unchanged baseline to compare against.
ENV MALLOC_ARENA_MAX=2

# Baked in at build time by CI (ADR-0015) — surfaced via GET /version so every
# dashboard can show which image + version is actually running.
ARG VERSION=dev
ARG GIT_SHA=unknown
ENV APP_VERSION=$VERSION
ENV GIT_SHA=$GIT_SHA

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
