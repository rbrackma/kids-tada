FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml .
COPY app/ ./app/

RUN pip install --no-cache-dir .

# Points config.py at the bind-mounted .env file (see compose.yml) — pydantic-settings
# only picks up the dynamic CHILD_N_* fields by reading a real file, not from the
# process environment alone.
ENV KIDS_TADA_ENV_FILE=/app/.env

# Baked in at build time by CI (ADR-0015) — surfaced via GET /version so every
# dashboard can show which image + version is actually running.
ARG VERSION=dev
ARG GIT_SHA=unknown
ENV APP_VERSION=$VERSION
ENV GIT_SHA=$GIT_SHA

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
