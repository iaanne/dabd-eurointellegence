FROM docker.io/python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

# Streamlit dan klien Trino untuk dashboard Gold (F-13).
RUN pip install --no-cache-dir --timeout 120 --retries 10 -e ".[dashboard]"

ENV PYTHONPATH=/app/src
EXPOSE 8501
