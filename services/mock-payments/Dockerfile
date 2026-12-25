FROM python:3.13-slim

WORKDIR /app

RUN groupadd --system --gid 1001 appuser \
    && useradd --system --uid 1001 --gid 1001 --home /app --shell /sbin/nologin appuser

COPY --chown=appuser:appuser mock_payments.py /app/mock_payments.py

ENV PORT=9000 \
    PYTHONUNBUFFERED=1

USER appuser
EXPOSE 9000

CMD ["python3", "mock_payments.py"]
