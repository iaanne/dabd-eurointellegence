#!/usr/bin/env bash
# Entrypoint worker Prefect: tunggu API, siapkan work pool, daftarkan deployment,
# lalu jalankan worker. Semua langkah idempoten supaya aman saat restart.
set -euo pipefail

export PREFECT_API_URL="${PREFECT_API_URL:-http://prefect-server:4200/api}"

echo "Menunggu Prefect API di ${PREFECT_API_URL}"
python - <<'PY'
import os
import sys
import time
import urllib.request

url = os.environ["PREFECT_API_URL"].rstrip("/") + "/health"
for _ in range(90):
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            if response.status == 200:
                print("Prefect API siap")
                sys.exit(0)
    except Exception:
        pass
    time.sleep(2)

print("Prefect API tidak merespons setelah 180 detik", file=sys.stderr)
sys.exit(1)
PY

if ! prefect work-pool inspect eurogrid-pool >/dev/null 2>&1; then
  echo "Membuat work pool eurogrid-pool"
  prefect work-pool create eurogrid-pool --type process
fi

echo "Mendaftarkan deployment dari prefect.yaml"
prefect deploy --all --prefect-file /app/prefect.yaml

echo "Memeriksa kebutuhan auto-catchup backfill"
python - <<'PY'
from datetime import datetime, timedelta, timezone

yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).date()
last_date = None
try:
    from eurogrid.bronze.warehouse import build_catalog
    from eurogrid.gold.warehouse import gold_namespace

    catalog = build_catalog()
    table_id = f"{gold_namespace()}.mart_daily_price"
    if catalog.table_exists(table_id):
        dates = [
            d
            for d in catalog.load_table(table_id)
            .scan(selected_fields=("event_date",))
            .to_arrow()["event_date"]
            .to_pylist()
            if d is not None
        ]
        if dates:
            last_date = max(dates)
except Exception as exc:
    print(f"Cek tanggal terakhir Gold dilewati ({exc}); pakai jendela bawaan 7 hari.")

if last_date is not None and last_date >= yesterday:
    print(f"Data sudah mutakhir hingga {last_date}; auto-catchup tidak diperlukan.")
else:
    if last_date is not None:
        start_date = min(last_date, yesterday - timedelta(days=6))
    else:
        start_date = yesterday - timedelta(days=6)
    try:
        from prefect.deployments import run_deployment

        run = run_deployment(
            name="bronze-daily/production",
            parameters={
                "start": start_date.isoformat(),
                "end": yesterday.isoformat(),
            },
            timeout=0,
            as_subflow=False,
            tags=["auto-catchup"],
            idempotency_key=f"auto-catchup-{start_date.isoformat()}-{yesterday.isoformat()}",
        )
        print(
            f"Auto-catchup dipicu ({start_date} s.d. {yesterday}): flow_run={run.id}"
        )
    except Exception as exc:
        print(f"Gagal memicu auto-catchup (worker tetap jalan): {exc}")
PY

echo "Menjalankan worker"
exec prefect worker start --pool eurogrid-pool --type process
