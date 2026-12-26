FROM python:3.13-slim AS base

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml /app/pyproject.toml
COPY app /app/app
COPY evals /app/evals
COPY alembic.ini /app/alembic.ini
COPY alembic /app/alembic
COPY seed /app/seed

FROM base AS dev
RUN pip install --upgrade pip && pip install -e ".[dev]" && mkdir -p /app/storage /deliverables
EXPOSE 8005
CMD ["sh", "-c", "alembic upgrade head && python -m app.services.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8005 --reload"]

FROM base AS prod
RUN pip install --upgrade pip \
    && pip install --no-cache-dir . \
    && groupadd --system --gid 1001 appuser \
    && useradd --system --uid 1001 --gid 1001 --home /app --shell /sbin/nologin appuser \
    && mkdir -p /app/storage /deliverables \
    && chown -R appuser:appuser /app /deliverables

USER appuser
EXPOSE 8005

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8005", "--workers", "2", "--proxy-headers", "--forwarded-allow-ips=*"]
