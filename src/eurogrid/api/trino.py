"""Klien Trino untuk API. Dipisah agar mudah diganti saat pengujian."""

from __future__ import annotations

import os

import trino


def run_query(sql: str) -> tuple[list[str], list[list]]:
    """Jalankan SQL ke Trino dan kembalikan nama kolom serta baris."""
    connection = trino.dbapi.connect(
        host=os.getenv("TRINO_HOST", "localhost"),
        port=int(os.getenv("TRINO_PORT", "8081")),
        user=os.getenv("TRINO_USER", "eurogrid"),
        catalog=os.getenv("TRINO_CATALOG", "iceberg"),
        schema=os.getenv("TRINO_SCHEMA", "gold"),
        request_timeout=float(os.getenv("TRINO_REQUEST_TIMEOUT", "30")),
    )
    try:
        cursor = connection.cursor()
        cursor.execute(sql)
        rows = cursor.fetchall()
        columns = [column[0] for column in cursor.description or []]
    finally:
        connection.close()
    return columns, rows
