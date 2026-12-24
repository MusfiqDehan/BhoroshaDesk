FROM python:3.13-slim

WORKDIR /app

COPY mock_payments.py /app/mock_payments.py

ENV PORT=9000 \
    PYTHONUNBUFFERED=1

EXPOSE 9000

CMD ["python3", "mock_payments.py"]
