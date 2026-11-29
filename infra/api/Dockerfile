FROM docker.io/python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

# FastAPI, PyJWT, dan klien Trino untuk API Gold (F-10, F-16).
RUN pip install --no-cache-dir --timeout 120 --retries 10 -e ".[api]"

ENV PYTHONPATH=/app/src
EXPOSE 8000
