FROM python:3.15-slim

WORKDIR /app

COPY pyproject.toml .
COPY app/ ./app/

RUN pip install --no-cache-dir .

# Points config.py at the bind-mounted .env file (see compose.yml). The module
# shares the repo's single .env with the kiosk backend, reading only its own
# FAMILYSAFETY_* keys out of it -- never the Microsoft sign-in, which lives on this
# module's own data volume instead (ADR-0066).
ENV KIDS_TADA_ENV_FILE=/app/.env

ARG VERSION=dev
ARG GIT_SHA=unknown
ENV APP_VERSION=$VERSION
ENV GIT_SHA=$GIT_SHA

EXPOSE 8008
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8008"]
