FROM python:3.13-slim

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

RUN pip install --upgrade pip && pip install -e ".[dev]" && mkdir -p /app/storage

EXPOSE 8005

CMD ["sh", "-c", "alembic upgrade head && python -m app.services.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8005"]
