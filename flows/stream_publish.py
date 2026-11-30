"""Flow penerbitan event stream ke Bronze dan Silver, lalu picu Gold.

Dijalankan tiap jam. Parquet hasil consumer Redpanda dibaca, event DE_LU
diterbitkan ke ``bronze.entsoe_actual_load_stream`` dan
``silver.entsoe_actual_load_stream``, lalu ``gold-daily`` dipicu tanpa menjalankan
ulang training/inference.
"""

from __future__ import annotations

from typing import Any

from prefect import flow, task

from eurogrid.observability.logging import configure_json_logging, flow_run_id

SERVICE = "eurogrid-stream-publish"

configure_json_logging(SERVICE)

RETRY_DELAYS = [30, 120]
TASK_TIMEOUT_SECONDS = 1800


@task(
    name="publish-stream",
    retries=2,
    retry_delay_seconds=RETRY_DELAYS,
    timeout_seconds=TASK_TIMEOUT_SECONDS,
    log_prints=True,
)
def publish_stream_task() -> dict[str, Any]:
    from eurogrid.streaming.sink import publish_stream

    hasil = publish_stream()
    print(
        f"Stream: Bronze {hasil['bronze']} baris, Silver {hasil['silver']} baris, "
        f"karantina {hasil['karantina']}, berkas gagal {hasil['berkas_gagal']}"
    )
    return hasil


@task(
    name="trigger-gold-stream",
    retries=2,
    retry_delay_seconds=RETRY_DELAYS,
    timeout_seconds=180,
    log_prints=True,
)
def trigger_gold_task(publish_run_id: str | None) -> dict[str, Any]:
    from prefect.deployments import run_deployment

    try:
        flow_run = run_deployment(
            name="gold-daily/production",
            parameters={"run_ml": False},
            timeout=0,
            as_subflow=False,
            tags=["dipicu-stream-publish"],
            idempotency_key=f"gold-after-stream-{publish_run_id or 'manual'}",
        )
    except Exception as exc:  # noqa: BLE001
        print(f"Gagal memicu Gold: {exc}")
        return {"triggered": False, "error": str(exc)}

    print(f"Gold dipicu setelah stream: {flow_run.id}")
    return {"triggered": True, "flow_run_id": str(flow_run.id)}


@flow(name="stream-publish", log_prints=True)
def stream_publish() -> dict[str, Any]:
    """Terbitkan event stream lalu picu Gold bila ada baris baru."""
    run_id = flow_run_id()
    configure_json_logging(SERVICE, run_id=run_id)
    hasil = publish_stream_task()
    if hasil["bronze"] == 0 and hasil["silver"] == 0:
        print("Tidak ada event stream baru; Gold tidak dipicu.")
        return {"publish": hasil, "gold_trigger": {"triggered": False}}
    trigger = trigger_gold_task(run_id)
    return {"publish": hasil, "gold_trigger": trigger}


if __name__ == "__main__":
    stream_publish()
