#!/usr/bin/env bash
# Backup EuroGrid Intelligence ke direktori berbeda (F-17).
# Isi: pg_dump ketiga database Postgres (katalog Iceberg, MLflow, Metabase),
# tar volume Garage (meta + data), artefak MLflow, dan state Prefect (SQLite).
# Penulis dihentikan sejenak agar salinan konsisten: metadata Iceberg ada di
# Postgres, data file ada di Garage, keduanya harus cocok satu sama lain.
#
# Pakai:
#   scripts/backup.sh              # backup dengan nama timestamp UTC
#   BACKUP_ROOT=/path scripts/backup.sh
set -euo pipefail

PREFIX="${COMPOSE_PROJECT:-eurogrid}"

BACKUP_ROOT="${BACKUP_ROOT:-$HOME/Backups/eurogrid}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="$BACKUP_ROOT/$STAMP"
mkdir -p "$DEST"

echo "== backup ke $DEST"
echo "-- waktu (UTC): $(date -u +%FT%TZ)"

WRITERS=(eurogrid-prefect-worker eurogrid-prefect-server eurogrid-iceberg-rest eurogrid-trino eurogrid-mlflow eurogrid-metabase eurogrid-streaming-producer eurogrid-streaming-consumer eurogrid-redpanda eurogrid-prometheus eurogrid-alertmanager eurogrid-alert-sink eurogrid-grafana eurogrid-marquez)

cleanup() {
  echo "-- nyalakan lagi"
  if podman container exists eurogrid-garage >/dev/null 2>&1; then
    podman start eurogrid-garage >/dev/null || echo "PERINGATAN: gagal menyalakan eurogrid-garage" >&2
    n=0
    until [ "$(podman inspect --format '{{.State.Health.Status}}' eurogrid-garage 2>/dev/null)" = "healthy" ] || [ "$n" -ge 60 ]; do
      sleep 2
      n=$((n + 1))
    done
  fi
  for c in "${WRITERS[@]}"; do
    if podman container exists "$c" >/dev/null 2>&1; then
      podman start "$c" >/dev/null 2>&1 || echo "PERINGATAN: gagal menyalakan $c" >&2
    fi
  done
}
trap cleanup EXIT

echo "-- hentikan penulis: ${WRITERS[*]}"
for c in "${WRITERS[@]}"; do
  if ! podman container exists "$c" >/dev/null 2>&1; then
    echo "-- lewati $c: container tidak ada"
    continue
  fi
  if ! podman stop --time 30 "$c" >/dev/null 2>&1; then
    echo "GAGAL menghentikan $c. Backup dibatalkan agar salinan tidak setengah jadi." >&2
    exit 1
  fi
done
podman stop --time 30 eurogrid-garage >/dev/null

echo "-- pg_dump (format custom)"
for db in iceberg mlflow metabase; do
  podman exec eurogrid-postgres pg_dump -U eurogrid --format=custom -f "/tmp/$db.dump" "$db"
  podman cp "eurogrid-postgres:/tmp/$db.dump" "$DEST/$db.dump"
  podman exec eurogrid-postgres rm -f "/tmp/$db.dump"
done
if podman inspect eurogrid-marquez-db >/dev/null 2>&1; then
  podman exec eurogrid-marquez-db pg_dump -U marquez --format=custom -f "/tmp/marquez.dump" marquez
  podman cp "eurogrid-marquez-db:/tmp/marquez.dump" "$DEST/marquez.dump"
  podman exec eurogrid-marquez-db rm -f "/tmp/marquez.dump"
fi

echo "-- tar volume garage-meta, garage-data, mlflow-data, prefect-data, redpanda-data, monitoring"
podman run --rm \
  -v "${PREFIX}_garage-meta":/src/garage-meta:ro,Z \
  -v "${PREFIX}_garage-data":/src/garage-data:ro,Z \
  -v "$DEST:/out:Z" \
  docker.io/library/postgres:16 \
  tar -C /src -cf /out/garage.tar garage-meta garage-data
podman run --rm \
  -v "${PREFIX}_mlflow-data":/src/mlflow-data:ro,Z \
  -v "$DEST:/out:Z" \
  docker.io/library/postgres:16 \
  tar -C /src -cf /out/mlflow.tar mlflow-data
podman run --rm \
  -v "${PREFIX}_prefect-data":/src/prefect-data:ro,Z \
  -v "$DEST:/out:Z" \
  docker.io/library/postgres:16 \
  tar -C /src -cf /out/prefect.tar prefect-data
if podman volume exists "${PREFIX}_redpanda-data" >/dev/null 2>&1; then
  podman run --rm \
    -v "${PREFIX}_redpanda-data":/src/redpanda-data:ro,Z \
    -v "$DEST:/out:Z" \
    docker.io/library/postgres:16 \
    tar -C /src -cf /out/redpanda.tar redpanda-data
fi
if podman volume exists "${PREFIX}_prometheus-data" >/dev/null 2>&1 && podman volume exists "${PREFIX}_grafana-data" >/dev/null 2>&1; then
  podman run --rm \
    -v "${PREFIX}_prometheus-data":/src/prometheus-data:ro,Z \
    -v "${PREFIX}_grafana-data":/src/grafana-data:ro,Z \
    -v "$DEST:/out:Z" \
    docker.io/library/postgres:16 \
    tar -C /src -cf /out/monitoring.tar prometheus-data grafana-data
fi
if podman volume exists "${PREFIX}_alertmanager-data" >/dev/null 2>&1 && podman volume exists "${PREFIX}_alerts-data" >/dev/null 2>&1; then
  podman run --rm \
    -v "${PREFIX}_alertmanager-data":/src/alertmanager-data:ro,Z \
    -v "${PREFIX}_alerts-data":/src/alerts-data:ro,Z \
    -v "$DEST:/out:Z" \
    docker.io/library/postgres:16 \
    tar -C /src -cf /out/alerts.tar alertmanager-data alerts-data
fi

echo "-- checksum"
( cd "$DEST" && md5sum ./*.dump ./*.tar > manifest.md5 )

cleanup
trap - EXIT

{
  echo "stamp=$STAMP"
  echo "created_utc=$(date -u +%FT%TZ)"
  echo "files=$(ls -1 "$DEST" | tr '\n' ' ')"
} > "$DEST/backup.info"

echo "== selesai. isi:"
du -sh "$DEST"/*
echo "manifest: $DEST/manifest.md5"
