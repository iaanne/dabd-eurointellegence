"""
ENTSO-E Redpanda Consumer — Pure Python implementation.

Reads JSON events from Redpanda using kafka-python-ng, validates them,
membuang duplikat secara persisten, menandai event terlambat, mengirim event
rusak ke DLQ, lalu menulis Parquet ke Bronze. Offset baru di-commit setelah
Parquet selesai ditulis, sehingga restart tidak kehilangan batch di memori.

No PySpark / JVM dependency — avoids spark-sql-kafka JAR
compatibility issues with PySpark 4.x.
"""

import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

import pyarrow as pa
import pyarrow.parquet as pq

from ..common.redpanda import create_redpanda_producer
from ..common.state import EventState

try:
    from kafka import KafkaConsumer
except ImportError:
    KafkaConsumer = None  # type: ignore

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config from environment (same vars as before)
# ---------------------------------------------------------------------------
REDPANDA_BROKERS = os.getenv("REDPANDA_BROKERS", "redpanda:9092")
REDPANDA_STREAM_TOPIC = os.getenv(
    "REDPANDA_STREAM_TOPIC", "entsoe.actual_load"
)
REDPANDA_GROUP_ID = os.getenv("REDPANDA_GROUP_ID", "eurogrid-bronze-writer")
REDPANDA_DLQ_TOPIC = os.getenv("REDPANDA_DLQ_TOPIC", "eurogrid.events.dlq")

BRONZE_PATH = Path(os.getenv("ENTSOE_BRONZE_PATH", "/data/bronze/entsoe_actual_load"))
CHECKPOINT_PATH = Path(os.getenv("ENTSOE_CHECKPOINT_PATH", "/data/checkpoints/entsoe_actual_load"))

VALID_COUNTRIES = {"DE_LU", "NL", "GB"}

# Flush a Parquet file after accumulating this many records
BATCH_SIZE = int(os.getenv("ENTSOE_BATCH_SIZE", "50"))

# How long (seconds) to wait before flushing even if batch not full
FLUSH_INTERVAL = int(os.getenv("ENTSOE_FLUSH_INTERVAL", "30"))

# Event yang lebih tua dari watermark dikurangi toleransi ini ditandai terlambat.
LATE_TOLERANCE = timedelta(
    minutes=int(os.getenv("ENTSOE_WATERMARK_MINUTES", "15"))
)

# Catatan dedup yang lebih tua dari ini dibuang agar SQLite tidak tumbuh terus.
DEDUP_RETENTION = timedelta(
    hours=int(os.getenv("ENTSOE_DEDUP_RETENTION_HOURS", "168"))
)

# ---------------------------------------------------------------------------
# PyArrow schema
# ---------------------------------------------------------------------------
ARROW_SCHEMA = pa.schema([
    pa.field("event_id",       pa.string()),
    pa.field("source",         pa.string()),
    pa.field("dataset",        pa.string()),
    pa.field("country_code",   pa.string()),
    pa.field("event_time",     pa.timestamp("us", tz="UTC")),
    pa.field("ingestion_time", pa.timestamp("us", tz="UTC")),
    pa.field("value",          pa.float64()),
    pa.field("unit",           pa.string()),
    pa.field("metadata",       pa.map_(pa.string(), pa.string())),
])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def parse_timestamp(value: str | None) -> datetime | None:
    """Try to parse an ISO timestamp string; return None on failure."""
    if not value:
        return None
    for fmt in (
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S+00:00",
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%dT%H:%M:%S.%f+00:00",
    ):
        try:
            dt = datetime.strptime(value, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def deserialize_message(payload: bytes) -> dict:
    """Ubah payload bytes menjadi dict, atau dict penanda kesalahan."""
    try:
        decoded = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {
            "_decode_error": str(exc),
            "_raw": payload.decode("utf-8", errors="replace")[:500],
        }
    if not isinstance(decoded, dict):
        return {
            "_decode_error": "payload bukan objek JSON",
            "_raw": str(decoded)[:500],
        }
    return decoded


def invalid_reason(record: dict) -> str | None:
    """Alasan record tidak layak diproses, atau None bila valid."""
    if record.get("_decode_error"):
        return "malformed_json"
    if not record.get("event_id"):
        return "missing_event_id"
    if record.get("country_code") not in VALID_COUNTRIES:
        return "invalid_country"
    if record.get("event_time") is None:
        return "missing_event_time"
    if parse_timestamp(record.get("event_time")) is None:
        return "invalid_event_time"
    if record.get("value") is None:
        return "missing_value"
    if not record.get("unit"):
        return "missing_unit"
    return None


def validate(record: dict) -> bool:
    """Return True if the record has all required fields and valid country."""
    return invalid_reason(record) is None


def classify(
    record: dict,
    state: EventState,
    topic: str,
    *,
    batch_ids: Iterable[str] | None = None,
    late_tolerance: timedelta | None = None,
    watermark: datetime | None = None,
) -> str:
    """Tentukan tindakan: ``dlq``, ``duplicate``, ``late``, atau ``ok``."""
    if invalid_reason(record):
        return "dlq"

    event_id = str(record["event_id"])
    if event_id in set(batch_ids or ()) or state.is_duplicate(event_id):
        return "duplicate"

    event_time = parse_timestamp(record["event_time"])
    current = watermark if watermark is not None else state.watermark(topic)
    tolerance = LATE_TOLERANCE if late_tolerance is None else late_tolerance
    if current is not None and event_time is not None:
        if event_time < current - tolerance:
            return "late"
    return "ok"


def to_arrow_row(record: dict, *, late: bool = False) -> dict:
    """Convert a parsed JSON dict to a dict ready for PyArrow."""
    event_time = parse_timestamp(record.get("event_time")) or datetime.now(timezone.utc)
    ingestion_time = parse_timestamp(record.get("ingestion_time")) or datetime.now(timezone.utc)
    metadata = dict(record.get("metadata") or {})
    if late:
        metadata["late"] = "true"
    return {
        "event_id":       record.get("event_id"),
        "source":         record.get("source", ""),
        "dataset":        record.get("dataset", ""),
        "country_code":   record.get("country_code"),
        "event_time":     event_time,
        "ingestion_time": ingestion_time,
        "value":          float(record.get("value", 0.0)),
        "unit":           record.get("unit", ""),
        "metadata":       list(metadata.items()),  # pa.map_ expects list of (k,v) tuples
    }


def flush_batch(rows: list[dict]) -> None:
    """Write a list of rows to partitioned Parquet under BRONZE_PATH."""
    if not rows:
        return

    # Group rows by country_code for partitioned write
    by_country: dict[str, list[dict]] = {}
    for row in rows:
        cc = row["country_code"]
        by_country.setdefault(cc, []).append(row)

    for country_code, country_rows in by_country.items():
        partition_dir = BRONZE_PATH / f"country_code={country_code}"
        partition_dir.mkdir(parents=True, exist_ok=True)

        # Build PyArrow table
        columns: dict[str, list] = {field.name: [] for field in ARROW_SCHEMA}
        for row in country_rows:
            for field in ARROW_SCHEMA:
                columns[field.name].append(row[field.name])

        table = pa.table(columns, schema=ARROW_SCHEMA)

        # Unique filename per flush, ditulis utuh lewat rename agar tidak parsial.
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        out_file = partition_dir / f"part-{ts}.parquet"
        tmp_file = out_file.with_suffix(".parquet.tmp")
        pq.write_table(table, tmp_file)
        os.replace(tmp_file, out_file)
        logger.info(
            "Flushed %d rows → %s", len(country_rows), out_file
        )


def send_to_dlq(
    producer,
    topic: str,
    record: dict,
    reason: str,
) -> None:
    """Kirim record bermasalah ke topik DLQ beserta alasannya."""
    raw = record.get("_raw")
    payload = {
        "event_id": record.get("event_id"),
        "country_code": record.get("country_code"),
        "reason": reason,
        "failed_at": datetime.now(timezone.utc).isoformat(),
        "topic": REDPANDA_STREAM_TOPIC,
        "consumer_group": REDPANDA_GROUP_ID,
        "record": {
            key: value
            for key, value in record.items()
            if key not in {"_raw", "_decode_error"}
        },
    }
    if raw is not None:
        payload["raw"] = raw
    key = payload["event_id"] or payload["country_code"] or "unknown"
    producer.send(topic, key=str(key), value=payload)


def flush_and_commit(consumer, state: EventState, topic: str, batch: list[dict]) -> None:
    """Tulis batch, catat dedup dan watermark, lalu commit offset."""
    if not batch:
        return
    flush_batch(batch)
    state.mark_seen_many(
        (row["event_id"], row["event_time"]) for row in batch
    )
    state.advance_watermark(topic, max(row["event_time"] for row in batch))
    state.prune(datetime.now(timezone.utc) - DEDUP_RETENTION)
    consumer.commit()


# ---------------------------------------------------------------------------
# Main consumer loop
# ---------------------------------------------------------------------------

def create_consumer() -> "KafkaConsumer":
    """Buat KafkaConsumer (klien Redpanda) dengan commit manual."""
    if KafkaConsumer is None:
        raise ImportError(
            "Pustaka 'kafka-python-ng' belum terpasang. Pasang dengan "
            "'uv sync --extra streaming' atau jalankan di dalam container streaming."
        )
    return KafkaConsumer(
        REDPANDA_STREAM_TOPIC,
        bootstrap_servers=REDPANDA_BROKERS,
        group_id=REDPANDA_GROUP_ID,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
        value_deserializer=deserialize_message,
        consumer_timeout_ms=5_000,   # StopIteration after 5 s idle
    )


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    logger.info("Starting EuroGrid ENTSO-E Consumer (pure Python)")
    logger.info(
        "Redpanda      : %s  topic=%s", REDPANDA_BROKERS, REDPANDA_STREAM_TOPIC
    )
    logger.info("Bronze path  : %s", BRONZE_PATH)
    logger.info("Checkpoint   : %s", CHECKPOINT_PATH)
    logger.info("DLQ topic    : %s", REDPANDA_DLQ_TOPIC)

    BRONZE_PATH.mkdir(parents=True, exist_ok=True)
    CHECKPOINT_PATH.mkdir(parents=True, exist_ok=True)

    state = EventState(CHECKPOINT_PATH / "state.sqlite")
    dlq_producer = create_redpanda_producer()
    consumer = create_consumer()

    batch: list[dict] = []
    batch_ids: set[str] = set()
    watermark = state.watermark(REDPANDA_STREAM_TOPIC)
    last_flush = time.monotonic()

    logger.info("Connected to Redpanda. Waiting for messages…")

    try:
        while True:
            try:
                for message in consumer:
                    record = message.value
                    action = classify(
                        record,
                        state,
                        REDPANDA_STREAM_TOPIC,
                        batch_ids=batch_ids,
                        watermark=watermark,
                    )

                    if action == "dlq":
                        reason = invalid_reason(record) or "unknown"
                        send_to_dlq(
                            dlq_producer,
                            REDPANDA_DLQ_TOPIC,
                            record,
                            reason,
                        )
                        dlq_producer.flush()
                        logger.warning(
                            "Event dikirim ke DLQ: reason=%s event_id=%s",
                            reason,
                            record.get("event_id"),
                        )
                        continue

                    if action == "duplicate":
                        logger.debug(
                            "Duplicate skipped: %s", record.get("event_id")
                        )
                        continue

                    late = action == "late"
                    batch.append(to_arrow_row(record, late=late))
                    batch_ids.add(str(record["event_id"]))
                    event_time = parse_timestamp(record["event_time"])
                    if event_time is not None and (
                        watermark is None or event_time > watermark
                    ):
                        watermark = event_time
                    if late:
                        logger.info(
                            "Event terlambat diterima: event_id=%s event_time=%s",
                            record.get("event_id"),
                            record.get("event_time"),
                        )

                    # Flush when batch is full
                    if len(batch) >= BATCH_SIZE:
                        flush_and_commit(
                            consumer, state, REDPANDA_STREAM_TOPIC, batch
                        )
                        batch.clear()
                        batch_ids.clear()
                        last_flush = time.monotonic()

            except StopIteration:
                # consumer_timeout_ms elapsed — no new messages
                pass

            # Flush on time interval even if batch not full
            if batch and (time.monotonic() - last_flush) >= FLUSH_INTERVAL:
                flush_and_commit(consumer, state, REDPANDA_STREAM_TOPIC, batch)
                batch.clear()
                batch_ids.clear()
                last_flush = time.monotonic()

    except KeyboardInterrupt:
        logger.info("Interrupted — flushing remaining %d records", len(batch))
        if batch:
            flush_and_commit(consumer, state, REDPANDA_STREAM_TOPIC, batch)
    finally:
        consumer.close()
        dlq_producer.flush()
        dlq_producer.close()
        state.close()
        logger.info("Consumer closed.")


if __name__ == "__main__":
    main()
