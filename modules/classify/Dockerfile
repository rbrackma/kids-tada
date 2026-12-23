FROM python:3.15-slim

WORKDIR /app

COPY pyproject.toml .
COPY app/ ./app/

RUN pip install --no-cache-dir .

ARG VERSION=dev
ARG GIT_SHA=unknown
ENV APP_VERSION=$VERSION
ENV GIT_SHA=$GIT_SHA

EXPOSE 8002
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002"]
