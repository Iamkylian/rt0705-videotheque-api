FROM python:3.12-slim AS base

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY docs/openapi.yaml ./docs/openapi.yaml


FROM base AS test

COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY tests ./tests
# deploy.sh + image_tag.py validated by tests/test_image_tag.py (P4-2)
COPY scripts ./scripts

ENV PYTHONPATH=/app

CMD ["pytest", "-q"]


FROM base AS runtime

ARG GIT_SHA=dev
ENV GIT_SHA=$GIT_SHA

COPY scripts/gunicorn_tls.sh /usr/local/bin/gunicorn_tls.sh
COPY scripts/healthcheck_https.py /usr/local/bin/healthcheck_https.py
RUN chmod 755 /usr/local/bin/gunicorn_tls.sh /usr/local/bin/healthcheck_https.py \
  && useradd --system app

USER app

EXPOSE 5000

# Default CMD is plain HTTP (CI / local without certs).
# Compose runtime overrides with gunicorn_tls.sh (TLS + optional mTLS).
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--threads", "2", "app.wsgi:app"]
