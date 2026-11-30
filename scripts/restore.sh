#!/usr/bin/env bash
# Verifikasi restore EuroGrid Intelligence (F-17).
#
# Mode bawaan: rehearsal non-destruktif, volume/ database live TIDAK disentuh.
#   1) restore tiap dump Postgres ke database scratch di instance yang sama,
#      bandingkan checksum isi tiap tabel dengan database live, lalu drop scratch.
#   2) ekstrak tar Garage/MLflow ke direktori scratch, bandingkan md5 tiap file
#      dengan isi volume live (baca read-only).
#   3) ekstrak tar Prefect dan jalankan integrity_check SQLite.
#
# Pakai --force untuk restore sungguhan (DESTRUKTIF): stack dihentikan, isi
# volume dan database live dihapus lalu diisi dari backup. Butuh CONFIRM=yes.
#
#   scripts/restore.sh <dir-backup>
#   CONFIRM=yes scripts/restore.sh <dir-backup> --force
set -euo pipefail

PREFIX="${COMPOSE_PROJECT:-eurogrid}"

SRC="${1:?butuh direktori backup, contoh ~/Backups/eurogrid/20261114T000000Z}"
FORCE="${2:-}"
VERIFY=/tmp/opencode/eurogrid-restore-verify
rm -rf "$VERIFY"
mkdir -p "$VERIFY"

note() { printf '== %s\n' "$*"; }

wait_postgres() {
  for _ in $(seq 1 30); do
    podman exec eurogrid-postgres pg_isready -U eurogrid >/dev/null 2>&1 && return 0
    sleep 2
  done
  return 1
}

wait_garage() {
  for _ in $(seq 1 60); do
    [ "$(podman inspect --format '{{.State.Health.Status}}' eurogrid-garage 2>/dev/null)" = "healthy" ] && return 0
    sleep 2
  done
  return 1
}

wait_trino() {
  for _ in $(seq 1 60); do
    podman exec eurogrid-trino trino --server http://localhost:8081 --execute "SELECT 1" >/dev/null 2>&1 && return 0
    sleep 3
  done
  return 1
}

empty_volume() {
  # Kosongkan isi volume di tempat. Menghapus volume gagal bila container lama
  # (termasuk dari project sebelumnya) masih mereferensikannya.
  podman run --rm -v "$1":/dst:Z docker.io/library/postgres:16 \
    sh -c 'find /dst -mindepth 1 -maxdepth 1 -exec rm -rf {} +'
}

# Tabel yang ditulis ulang saat Metabase hidup (catatan heartbeat Quartz dan
# properti startup seperti startup-time-millis), dibandingkan per jumlah baris saja.
VOLATILE_TABLES="setting qrtz_scheduler_state qrtz_triggers qrtz_cron_triggers qrtz_job_details qrtz_fired_triggers qrtz_simprop_triggers qrtz_simple_triggers qrtz_paused_trigger_grps task_history login_history"

note "checksum manifest"
( cd "$SRC" && md5sum -c manifest.md5 )

note "verifikasi Postgres (scratch database, non-destruktif)"
for db in iceberg mlflow metabase; do
  scratch="${db}_restore_verify"
  podman exec eurogrid-postgres dropdb -U eurogrid --if-exists "$scratch"
  podman exec eurogrid-postgres createdb -U eurogrid "$scratch"
  podman cp "$SRC/$db.dump" "eurogrid-postgres:/tmp/$db.dump"
  podman exec eurogrid-postgres pg_restore -U eurogrid -d "$scratch" --no-owner "/tmp/$db.dump" >/dev/null
  podman exec eurogrid-postgres rm -f "/tmp/$db.dump"

  tables=$(podman exec eurogrid-postgres psql -U eurogrid -d "$db" -Atc \
    "SELECT relname FROM pg_class WHERE relkind='r' AND relnamespace='public'::regnamespace ORDER BY 1")
  ok=1
  while IFS= read -r t; do
    [ -z "$t" ] && continue
    if [[ " $VOLATILE_TABLES " == *" $t "* ]]; then
      a=$(podman exec eurogrid-postgres psql -U eurogrid -d "$db" -Atc "SELECT count(*) FROM public.\"$t\"")
      b=$(podman exec eurogrid-postgres psql -U eurogrid -d "$scratch" -Atc "SELECT count(*) FROM public.\"$t\"")
      if [ "$a" -eq "$b" ]; then
        echo "  $db.$t VOLATILE-OK (jumlah baris $a; isi berubah saat aplikasi hidup)"
      elif [ "$a" -gt "$b" ]; then
        echo "  $db.$t VOLATILE-GROWTH (backup=$b, live=$a; baris bertambah setelah backup, isi backup utuh)"
      else
        echo "  $db.$t VOLATILE-HILANG (live=$a < backup=$b)"
        ok=0
      fi
      continue
    fi
    a=$(podman exec eurogrid-postgres psql -U eurogrid -d "$db" -Atc \
      "SELECT coalesce(md5(string_agg(m, '' ORDER BY m)), 'empty') FROM (SELECT md5(t::text) AS m FROM public.\"$t\" t) s")
    b=$(podman exec eurogrid-postgres psql -U eurogrid -d "$scratch" -Atc \
      "SELECT coalesce(md5(string_agg(m, '' ORDER BY m)), 'empty') FROM (SELECT md5(t::text) AS m FROM public.\"$t\" t) s")
    if [ "$a" = "$b" ]; then
      echo "  $db.$t OK"
    else
      echo "  $db.$t MISMATCH ($a vs $b)"
      ok=0
    fi
  done <<< "$tables"
  podman exec eurogrid-postgres dropdb -U eurogrid "$scratch"
  [ "$ok" -eq 1 ] || { echo "GAGAL: $db tidak cocok"; exit 1; }
done

note "verifikasi arsip tar (ekstrak scratch, bandingkan md5, non-destruktif)"
mkdir -p "$VERIFY/garage" "$VERIFY/mlflow"
tar -xf "$SRC/garage.tar" -C "$VERIFY/garage"
tar -xf "$SRC/mlflow.tar" -C "$VERIFY/mlflow"
live=$(podman run --rm \
  -v "${PREFIX}_garage-meta":/src/garage-meta:ro,Z \
  -v "${PREFIX}_garage-data":/src/garage-data:ro,Z \
  -v "${PREFIX}_mlflow-data":/src/mlflow-data:ro,Z \
  docker.io/library/postgres:16 \
  sh -c 'cd /src && find . -type f -exec md5sum {} + | sed "s| \./| |;s|^\./||"')
back=$( { (cd "$VERIFY/garage" && find . -type f -exec md5sum {} +); (cd "$VERIFY/mlflow" && find . -type f -exec md5sum {} +); } | sed 's| \./| |;s|^\./||' )
# Berkas -shm adalah indeks memori bersama SQLite. garage-meta/db.sqlite dan
# -wal ikut berubah saat Garage hidup (checkpoint dan metadata runtime), jadi
# keduanya diperiksa dengan integrity_check, bukan md5 terhadap kondisi live.
shm_live=$(printf '%s\n' "$live" | grep -c -- '-shm$' || true)
shm_back=$(printf '%s\n' "$back" | grep -c -- '-shm$' || true)
sqlite_live=$(printf '%s\n' "$live" | grep -cE 'garage-meta/db\.sqlite' || true)
sqlite_back=$(printf '%s\n' "$back" | grep -cE 'garage-meta/db\.sqlite' || true)
live=$(printf '%s\n' "$live" | grep -v -- '-shm$' | grep -vE 'garage-meta/db\.sqlite' || true)
back=$(printf '%s\n' "$back" | grep -v -- '-shm$' | grep -vE 'garage-meta/db\.sqlite' || true)
echo "  (dikecualikan: berkas -shm dan garage-meta/db.sqlite*, live=$shm_live+$sqlite_live, backup=$shm_back+$sqlite_back)"
if [ "$(printf '%s\n' "$live" | sort)" = "$(printf '%s\n' "$back" | sort)" ]; then
  echo "  garage-meta + garage-data + mlflow-data OK ($(printf '%s\n' "$live" | grep -c .) berkas)"
else
  echo "  SELISIH antara arsip dan volume live:"
  diff <(printf '%s\n' "$live" | sort) <(printf '%s\n' "$back" | sort) | head -20
  exit 1
fi

mkdir -p "$VERIFY/prefect"
tar -xf "$SRC/prefect.tar" -C "$VERIFY/prefect"

note "verifikasi arsip Prefect dan database Garage"
python3 - "$VERIFY/garage/garage-meta/db.sqlite" "$VERIFY/prefect/prefect-data/prefect.db" <<'PY'
import sqlite3
import sys

for path in sys.argv[1:]:
    connection = sqlite3.connect(path)
    try:
        result = connection.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        connection.close()
    print(f"  {path.rsplit('/', 1)[-1]} integrity_check: {result}")
    if result != "ok":
        raise SystemExit(1)
PY

note "rehearsal selesai: semua arsip cocok dengan kondisi live"
rm -rf "$VERIFY"

if [ "$FORCE" = "--force" ]; then
  [ "${CONFIRM:-}" = "yes" ] || { echo "restore destruktif butuh CONFIRM=yes"; exit 1; }
  START_EPOCH=$(date +%s)
  note "RESTORE DESTRUKTIF: hentikan stack, kosongkan volume/database, isi dari backup"
  podman-compose -p "$PREFIX" stop >/dev/null 2>&1 || true

  podman start eurogrid-postgres >/dev/null
  wait_postgres || { echo "GAGAL: Postgres tidak siap"; exit 1; }
  for db in iceberg mlflow metabase; do
    podman exec eurogrid-postgres dropdb -U eurogrid --if-exists "$db"
    podman exec eurogrid-postgres createdb -U eurogrid "$db"
    podman cp "$SRC/$db.dump" "eurogrid-postgres:/tmp/$db.dump"
    podman exec eurogrid-postgres pg_restore -U eurogrid -d "$db" --no-owner "/tmp/$db.dump"
    podman exec eurogrid-postgres rm -f "/tmp/$db.dump"
  done

  if [ -f "$SRC/marquez.dump" ] && podman inspect eurogrid-marquez-db >/dev/null 2>&1; then
    podman start eurogrid-marquez-db >/dev/null
    for _ in $(seq 1 30); do
      podman exec eurogrid-marquez-db pg_isready -U marquez >/dev/null 2>&1 && break
      sleep 2
    done
    podman exec eurogrid-marquez-db dropdb -U marquez --if-exists marquez
    podman exec eurogrid-marquez-db createdb -U marquez marquez
    podman cp "$SRC/marquez.dump" "eurogrid-marquez-db:/tmp/marquez.dump"
    podman exec eurogrid-marquez-db pg_restore -U marquez -d marquez --no-owner "/tmp/marquez.dump"
    podman exec eurogrid-marquez-db rm -f "/tmp/marquez.dump"
  fi

  for volume in \
    "${PREFIX}_garage-data" "${PREFIX}_garage-meta" \
    "${PREFIX}_mlflow-data" "${PREFIX}_prefect-data"; do
    podman volume exists "$volume" >/dev/null 2>&1 || podman volume create "$volume" >/dev/null
    empty_volume "$volume"
  done
  podman run --rm -v "${PREFIX}_garage-meta":/dst/garage-meta:Z -v "${PREFIX}_garage-data":/dst/garage-data:Z -v "$SRC:/src:ro,Z" docker.io/library/postgres:16 \
    tar -C /dst -xf /src/garage.tar
  podman run --rm -v "${PREFIX}_mlflow-data":/dst/mlflow-data:Z -v "$SRC:/src:ro,Z" docker.io/library/postgres:16 \
    tar -C /dst -xf /src/mlflow.tar
  podman run --rm -v "${PREFIX}_prefect-data":/dst/prefect-data:Z -v "$SRC:/src:ro,Z" docker.io/library/postgres:16 \
    tar -C /dst -xf /src/prefect.tar
  if [ -f "$SRC/redpanda.tar" ]; then
    podman volume exists "${PREFIX}_redpanda-data" >/dev/null 2>&1 || podman volume create "${PREFIX}_redpanda-data" >/dev/null
    empty_volume "${PREFIX}_redpanda-data"
    podman run --rm -v "${PREFIX}_redpanda-data":/dst/redpanda-data:Z -v "$SRC:/src:ro,Z" docker.io/library/postgres:16 \
      tar -C /dst -xf /src/redpanda.tar
  fi
  if [ -f "$SRC/monitoring.tar" ]; then
    for mv in "${PREFIX}_prometheus-data" "${PREFIX}_grafana-data"; do
      podman volume exists "$mv" >/dev/null 2>&1 || podman volume create "$mv" >/dev/null
      empty_volume "$mv"
    done
    podman run --rm -v "${PREFIX}_prometheus-data":/dst/prometheus-data:Z -v "${PREFIX}_grafana-data":/dst/grafana-data:Z -v "$SRC:/src:ro,Z" docker.io/library/postgres:16 \
      tar -C /dst -xf /src/monitoring.tar
  fi
  if [ -f "$SRC/alerts.tar" ]; then
    for av in "${PREFIX}_alertmanager-data" "${PREFIX}_alerts-data"; do
      podman volume exists "$av" >/dev/null 2>&1 || podman volume create "$av" >/dev/null
      empty_volume "$av"
    done
    podman run --rm -v "${PREFIX}_alertmanager-data":/dst/alertmanager-data:Z -v "${PREFIX}_alerts-data":/dst/alerts-data:Z -v "$SRC:/src:ro,Z" docker.io/library/postgres:16 \
      tar -C /dst -xf /src/alerts.tar
  fi

  podman start eurogrid-postgres eurogrid-garage >/dev/null
  wait_garage || { echo "GAGAL: Garage tidak sehat setelah restore"; exit 1; }
  for container in \
    eurogrid-iceberg-rest eurogrid-trino eurogrid-mlflow eurogrid-metabase \
    eurogrid-prefect-server eurogrid-prefect-worker \
    eurogrid-redpanda eurogrid-prometheus eurogrid-alertmanager eurogrid-alert-sink eurogrid-grafana eurogrid-marquez \
    eurogrid-dashboard eurogrid-api; do
    if podman inspect "$container" >/dev/null 2>&1; then
      podman start "$container" >/dev/null 2>&1 || true
    else
      echo "  peringatan: container $container tidak ada; buat ulang dengan podman-compose up -d"
    fi
  done
  wait_trino || { echo "GAGAL: Trino tidak siap setelah restore"; exit 1; }

  END_EPOCH=$(date +%s)
  note "restore destruktif selesai dalam $((END_EPOCH - START_EPOCH)) detik; stack dinyalakan"
  note "verifikasi berikutnya: checksum Gold, query Trino, dan daftar deployment Prefect"
fi
