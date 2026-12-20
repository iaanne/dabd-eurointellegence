# EuroGrid Intelligence

Platform data kelistrikan Eropa: menarik pembangkitan, beban, harga, dan cuaca
dari tiga penyedia terbuka, menyimpannya ke lakehouse Bronze yang dapat direplay,
menerbitkannya sebagai tabel Iceberg di Garage S3, lalu menyajikannya lewat Trino.

> Tugas besar mata kuliah, memakai data terbuka. Bukan layanan produksi.

## Status

| Increment | Isi | Bukti |
| --- | --- | --- |
| 1 | Sumber ke Bronze: Energy-Charts dan Open-Meteo, batch idempoten dari checksum | [`docs/evidence/2026-11-09-ingest-bronze.md`](docs/evidence/2026-11-09-ingest-bronze.md) |
| 2 | Garage S3, Web UI, katalog Iceberg REST, smoke test tulis baca | [`docs/evidence/2026-11-10-garage-iceberg.md`](docs/evidence/2026-11-10-garage-iceberg.md) |
| 3 | Deployment Prefect harian, work pool, retry, jadwal 05:00 | [`docs/evidence/2026-11-10-prefect-deployment.md`](docs/evidence/2026-11-10-prefect-deployment.md) |
| 4 | ENTSO-E, katalog Iceberg di Postgres, tabel Bronze di Garage, arsip batch mentah | [`docs/evidence/2026-11-10-entsoe-postgres-iceberg.md`](docs/evidence/2026-11-10-entsoe-postgres-iceberg.md) |
| 5 | Redpanda broker dan topic, Trino membaca Bronze dari Garage | [`docs/evidence/2026-11-13-redpanda-trino.md`](docs/evidence/2026-11-13-redpanda-trino.md) |
| 6 | Pelengkap F-01 (MLflow, Metabase, Prometheus, Grafana) dan F-17 (backup, rehearsal restore, uji restart) | [`docs/evidence/2026-11-14-platform-f01-f17.md`](docs/evidence/2026-11-14-platform-f01-f17.md) |
| 7 | Silver quality gate, revisi sumber, katalog dan lineage, metrik dan log, lima alert (F-08, F-09, F-14, F-15) | [`docs/evidence/2026-11-18-silver-quality-gate.md`](docs/evidence/2026-11-18-silver-quality-gate.md) |
| 8 | Streaming ENTSO-E ke Redpanda, consumer menulis parquet ke Bronze (F-04, F-05) | [`docs/evidence/2026-11-13-redpanda-trino.md`](docs/evidence/2026-11-13-redpanda-trino.md) |
| 9 | Dashboard Gold dengan Streamlit, empat metrik bisnis dan dua filter (F-13) | [`docs/evidence/2026-11-29-dashboard-streamlit.md`](docs/evidence/2026-11-29-dashboard-streamlit.md) |
| 10 | API Gold dengan FastAPI, JWT, tiga peran, dan audit log (F-10 API, F-16) | [`docs/evidence/2026-11-29-api-jwt.md`](docs/evidence/2026-11-29-api-jwt.md) |
| 11 | Event-time, dedup persisten, DLQ, dan commit manual pada consumer stream (F-04, F-05) | [`docs/evidence/2026-11-29-streaming-event-time.md`](docs/evidence/2026-11-29-streaming-event-time.md) |
| 12 | Restore destruktif penuh, RTO 88 detik, RPO 0 untuk snapshot, Gold tanpa duplikasi (F-17) | [`docs/evidence/2026-11-29-restore-rto-rpo.md`](docs/evidence/2026-11-29-restore-rto-rpo.md) |
| 13 | Jembatan batch stream ke Bronze, Silver, Gold, dan grafik rekonsiliasi dashboard | [`docs/evidence/2026-11-30-stream-batch-bridge.md`](docs/evidence/2026-11-30-stream-batch-bridge.md) |
| 14 | Keluaran 10 query Gold di Trino, jumlah baris dan tiga contoh per query (F-10 SQL) | [`docs/evidence/2026-11-30-gold-10-queries.md`](docs/evidence/2026-11-30-gold-10-queries.md) |
| 15 | Backfill idempoten, dua eksperimen MLflow, artefak model, dan prediksi dengan payload rusak (F-03, F-11, F-12) | [`docs/evidence/2026-11-30-ml-and-backfill.md`](docs/evidence/2026-11-30-ml-and-backfill.md) |
| 16 | Gold untuk DE dan NL, perbaikan dedup Bronze lintas negara, dan model day-ahead 24 jam (F-06, F-11, F-12) | [`docs/evidence/2026-12-07-nl-gold-day-ahead.md`](docs/evidence/2026-12-07-nl-gold-day-ahead.md) |

Tabel Bronze di namespace `bronze` (snapshot 7 Desember 2026):

| Tabel | Isi | Baris saat ini |
| --- | --- | --- |
| `bronze.energy_charts_public_power` | Pembangkitan per jenis, DE dan NL | 100.128 |
| `bronze.energy_charts_price` | Harga DE-LU dan NL | 5.472 |
| `bronze.open_meteo_weather_hourly` | Cuaca Berlin dan Amsterdam per jam | 5.472 |
| `bronze.entsoe_actual_load` | Beban aktual DE dan NL dari ENTSO-E | 5.568 |
| `bronze.entsoe_actual_load_stream` | Hasil stream-publish DE_LU | 707 |

Jumlah baris bergerak mengikuti rentang yang di-ingest. Silver tersedia lewat
quality gate di `flows/silver_daily.py`, Gold dibangun oleh `flows/gold_daily.py`,
dan dashboard analitik ada di `src/eurogrid/dashboard/`.
Rencana lengkap ada di [`docs/PRD.md`](docs/PRD.md) dan
[`docs/architecture.md`](docs/architecture.md).

## Struktur

```
src/eurogrid/       paket Python: klien sumber, writer Bronze, publikasi Iceberg, CLI
flows/              flow Prefect untuk ingest harian
scripts/            pembuat dokumen dan dek, smoke test Iceberg, backup dan restore
infra/garage/       konfigurasi Garage
infra/iceberg/      image Iceberg REST dengan driver JDBC Postgres
infra/prefect/      Dockerfile dan entrypoint worker Prefect
infra/trino/        konfigurasi Trino dan katalog Iceberg
infra/mlflow/       image MLflow dengan driver Postgres
infra/dashboard/    image Streamlit untuk dashboard Gold
infra/prometheus/   target scrape Prometheus
infra/grafana/      provisioning datasource Grafana
tests/              uji otomatis pytest
docs/               PRD, arsitektur, kontrak data, dan bukti pengujian
compose.yaml        seluruh stack: storage, katalog, orkestrasi, serving, monitoring
prefect.yaml        definisi deployment Prefect
Makefile            perintah harian
```

## Prasyarat

- `uv` untuk lingkungan Python.
- Python 3.12, dapat diunduh otomatis oleh `uv`.
- Podman dan `podman-compose` untuk menjalankan container.
- Token ENTSO-E aktif untuk dataset `actual_load`.

## Instalasi

```bash
cp .env.example .env      # isi kredensial, lihat bagian Menyiapkan Garage
uv sync --extra dev
make test
```

## Urutan menjalankan dari nol

Ikuti berurutan. Semua perintah `make` memakai project Podman `eurogrid`, jadi
container proyek lain tidak ikut tersentuh.

### 1. Siapkan berkas dan dependensi

```bash
cp .env.example .env
chmod 600 .env
uv sync --extra dev
make test
```

Isi `.env` sebelum melanjutkan: `ENTSOE_API_TOKEN`, `POSTGRES_PASSWORD`,
`GRAFANA_ADMIN_PASSWORD`, dan `API_JWT_SECRET` minimal 32 karakter. Buat
`API_JWT_SECRET` dengan `openssl rand -hex 32`. Nilai
`GARAGE_S3_ACCESS_KEY` dan `GARAGE_S3_SECRET_KEY` diisi pada langkah 2 setelah
kunci Garage dibuat. Bila `API_JWT_SECRET` kosong, API membuat rahasia acak per
proses, sehingga token tidak berlaku setelah restart.

### 2. Nyalakan storage dan katalog

```bash
podman-compose -p eurogrid up -d garage garage-webui postgres
podman ps --filter name=eurogrid-garage --format '{{.Names}} {{.Status}}'
```

Bucket dan kunci Garage hanya dibuat sekali. Lewati perintah `create` bila bucket
sudah ada.

```bash
podman exec eurogrid-garage /garage bucket create eurogrid-bronze
podman exec eurogrid-garage /garage bucket create eurogrid-warehouse
podman exec eurogrid-garage /garage key create eurogrid-app
```

Perintah terakhir mencetak Key ID dan Secret key. Salin keduanya ke `.env`
sebagai `GARAGE_S3_ACCESS_KEY` dan `GARAGE_S3_SECRET_KEY`, lalu beri izin pada
kedua bucket:

```bash
podman exec eurogrid-garage /garage bucket allow --read --write --owner eurogrid-bronze --key eurogrid-app
podman exec eurogrid-garage /garage bucket allow --read --write --owner eurogrid-warehouse --key eurogrid-app
```

### 3. Nyalakan katalog Iceberg dan Trino

```bash
podman-compose -p eurogrid up -d iceberg-rest trino
podman exec eurogrid-trino trino --execute "SHOW SCHEMAS FROM iceberg"
```

Tunggu sampai perintah terakhir menampilkan `bronze`, `silver`, dan `gold`. Trino
butuh sekitar 30 sampai 60 detik pada start pertama.

### 4. Tarik data batch

```bash
make demo
```

Empat dataset batch: `public_power` DE dan NL, `price` DE-LU dan NL, cuaca
Berlin dan Amsterdam, serta beban aktual DE dan NL dari ENTSO-E. Bila token
ENTSO-E belum aktif, jalankan tiga dataset pertama saja:

```bash
make demo-power demo-price demo-weather
```

### 5. Jalankan pipeline Bronze, Silver, dan Gold

Jalur utama memakai Prefect. Lineage opsional dinyalakan lebih dulu agar event
OpenLineage punya tujuan.

```bash
podman-compose -p eurogrid up -d marquez-db marquez marquez-web   # opsional
make prefect-up
make prefect-deploy
make prefect-run
```

Urutan yang terjadi:

1. `bronze-daily` menarik data tujuh hari terakhir.
2. Bronze diterbitkan ke Iceberg dan arsip mentah disalin ke Garage.
3. `trigger-silver` memicu `silver-daily` setelah Bronze selesai.
4. Quality gate Silver berjalan, lalu `silver-daily` memicu `gold-daily`.
5. Gold membangun tiga mart dan menjalankan batch inference.

Pantau di http://localhost:4200 atau ikuti log worker dengan `make prefect-logs`.
Start pertama membangun image worker dan membutuhkan jaringan.

Alternatif tanpa Prefect, hanya bila tabel Silver sudah ada:

```bash
make publish-iceberg
make sync-bronze
uv run --extra iceberg eurogrid publish-gold
```

### 6. Cek tabel Gold

```bash
make trino-query Q="SELECT COUNT(*) FROM iceberg.gold.mart_hourly_mix"
make trino-query Q="SELECT COUNT(*) FROM iceberg.gold.mart_daily_price"
```

Keduanya harus mengembalikan angka lebih dari nol. Bila nol, Gold belum terisi
dan dashboard akan menampilkan keadaan kosong.

### 7. Latih model dan tulis prediksi

```bash
make mlflow-up
make train-ml
make predict-ml
```

`train-ml` mencatat dua eksperimen ke MLflow di http://127.0.0.1:5000.
`predict-ml` menulis tabel `gold.ml_load_predictions`, yang dipakai grafik
prediksi di dashboard dan endpoint `/v1/predictions`.

Prakiraan day-ahead 24 jam untuk Jerman dan Belanda memakai model terpisah:

```powershell
uv run --extra iceberg eurogrid train-day-ahead
uv run --extra iceberg eurogrid predict-day-ahead --target-date 2026-12-21
```

Tabel `gold.mart_forecast_features` harus memiliki 24 fitur berurutan pada hari
UTC sebelum tanggal target. `predict-day-ahead` menyimpan evaluasi historis dan
prediksi ke depan di `gold.ml_load_predictions_day_ahead`; aktual untuk titik
masa depan tetap kosong sampai datanya tersedia. Fitur cuaca saat ini adalah
observasi pada hari keputusan, bukan ramalan cuaca untuk hari target.

Flow `gold-daily` menjalankan pelatihan dan prakiraan day-ahead otomatis setelah
Silver lolos quality gate. Pada deployment terjadwal, tanggal target bawaan
adalah tanggal UTC saat flow berjalan. Setelah mengubah kode,
daftarkan ulang deployment dengan
`docker compose exec prefect-worker prefect deploy --all --prefect-file /app/prefect.yaml`.

### 8. Streaming opsional

```bash
make streaming-build
make streaming-up
make streaming-logs
make stream-publish      # terbitkan event stream ke Bronze, Silver, lalu Gold
```

Streaming menulis parquet ke `data/bronze/entsoe_actual_load/`. Build pertama
membutuhkan jaringan. Bila `streaming-build` dilewati, image lama bisa tertinggal.
`make stream-publish` menjalankan jembatan stream yang sama dengan deployment
Prefect `stream-publish/hourly`.

### 9. Nyalakan dashboard Gold

```bash
make dashboard-up
```

Buka http://127.0.0.1:8501. Dasbor membaca tabel Gold lewat Trino. Kalau port
8501 sudah dipakai, hentikan aplikasi lain atau jalankan di host dengan port lain:

```bash
uv run --extra dashboard streamlit run src/eurogrid/dashboard/app.py --server.port 8511
```

### 10. Nyalakan API Gold

```bash
make api-up
```

Dokumentasi interaktif ada di http://127.0.0.1:8000/docs. Tanpa
`EUROGRID_API_USERS`, API memakai akun demo `viewer`, `operator`, dan `admin`
dengan kata sandi sama dengan nama akun. Contoh memanggil endpoint:

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"viewer","password":"viewer"}' | jq -r .access_token)

curl -s "http://127.0.0.1:8000/v1/price/daily?start=2026-11-16&end=2026-11-22" \
  -H "Authorization: Bearer $TOKEN"
```

### 11. Nyalakan monitoring dan alert

```bash
make monitoring-up
```

Prometheus di http://127.0.0.1:9090, Grafana di http://127.0.0.1:3001, dan
Alertmanager di http://127.0.0.1:9093. Penerima alert lokal ada di
http://127.0.0.1:8080/alerts. Lineage, bila dinyalakan pada langkah 5, terlihat
di http://127.0.0.1:3002.

### 12. Nyalakan seluruh stack sekaligus

Setelah langkah 1 sampai 6 selesai, sisa service dapat dinyalakan bersama:

```bash
podman-compose -p eurogrid up -d --build
```

Perintah ini membangun image Iceberg, worker Prefect, streaming, dashboard, dan
API. Start pertama bisa memakan beberapa menit dan membutuhkan jaringan.

### 13. Mematikan stack

```bash
podman-compose -p eurogrid stop
```

Data tetap tersimpan di volume Podman. Jangan memakai `down -v` kecuali memang
ingin menghapus Garage, Postgres, dan seluruh tabel Iceberg.

### Ringkasan urutan

```text
.env dan dependensi
garage + postgres
bucket dan key Garage
iceberg-rest + trino
make demo
prefect-up + prefect-deploy + prefect-run
cek Gold di Trino
mlflow + train-ml + predict-ml
dashboard-up
api-up
monitoring-up
```

`make demo` menarik empat sumber dan `make test` menjalankan seluruh uji. Bila
`make` tidak tersedia, misalnya PowerShell di Windows, perintah yang setara
adalah `uv sync --extra dev` lalu `uv run pytest`.

`uv run pytest` adalah satu perintah tes yang dipakai `make test`, jadi hasilnya
sama. Hasil `make test` saat ini: 168 tes lulus.

## Stack container

```bash
podman-compose -p eurogrid up -d
```

| Layanan | Alamat | Catatan |
| --- | --- | --- |
| Garage S3 API | http://localhost:3900 | kredensial dari `.env` |
| Garage Admin API | http://localhost:3903 | token di `infra/garage/garage.toml` |
| Garage Web UI | http://127.0.0.1:3909 | hanya localhost |
| Postgres | 127.0.0.1:5432 | backend katalog Iceberg, database `iceberg` |
| Iceberg REST | http://localhost:8181 | katalog `eurogrid`, metadata di Postgres |
| Prefect UI | http://localhost:4200 | server dan worker |
| Redpanda Kafka API | http://localhost:9092 | topic `eurogrid.events` dan `eurogrid.events.dlq` |
| Redpanda Admin API | http://127.0.0.1:9644 | hanya localhost |
| Redpanda HTTP Proxy | http://localhost:38082 | Pandaproxy |
| Trino | http://localhost:8081 | katalog `iceberg`, koneksi ke Iceberg REST |
| MLflow | http://127.0.0.1:5000 | eksperimen Jim (F-11), backend Postgres dan volume `mlflow-data` |
| Metabase | http://localhost:3000 | masih ada di stack, tetapi dashboard El (F-13) memakai Streamlit |
| Dashboard Streamlit | http://127.0.0.1:8501 | dashboard El (F-13) membaca tabel Gold lewat Trino |
| API Gold | http://127.0.0.1:8000 | FastAPI, JWT, peran, dan audit log; `/docs` untuk OpenAPI |
| Marquez API | http://127.0.0.1:5001 | lineage OpenLineage |
| Marquez Web | http://127.0.0.1:3002 | tampilan lineage |
| Prometheus | http://127.0.0.1:9090 | metrik pipeline, node, dan Redpanda |
| Grafana | http://127.0.0.1:3001 | dashboard `EuroGrid Pipeline` (F-14), admin dari `GRAFANA_ADMIN_PASSWORD` |
| Exporter metrik | http://127.0.0.1:9101/metrics | angka mentah yang dibaca Prometheus |
| Node exporter | http://127.0.0.1:9100/metrics | CPU, memori, disk host |
| Alertmanager | http://127.0.0.1:9093 | status alert yang sedang aktif |
| Penerima alert | http://127.0.0.1:8080/alerts | riwayat alert lokal (JSON) |

Image `infra/iceberg/Dockerfile` menambahkan driver JDBC Postgres ke image
`apache/iceberg-rest-fixture`. Tanpa driver itu katalog tidak dapat memakai
Postgres. Build pertama membutuhkan internet untuk mengunduh driver dari Maven
Central. Metadata katalog bertahan ketika container dibuat ulang karena disimpan
di volume `pg-data`.

## Menyiapkan Garage

Bucket `eurogrid-bronze` dan `eurogrid-warehouse` sudah dibuat di cluster lokal.
Bucket pertama menyimpan arsip batch mentah, bucket kedua menyimpan tabel Iceberg.
Kredensial dibuat sekali lalu disimpan di `.env` sebagai `GARAGE_S3_ACCESS_KEY`
dan `GARAGE_S3_SECRET_KEY`. Cara termudah lewat Web UI di
http://127.0.0.1:3909 pada menu Keys, atau lewat CLI:

```bash
podman exec eurogrid-garage /garage status
podman exec eurogrid-garage /garage bucket create eurogrid-bronze
podman exec eurogrid-garage /garage key create eurogrid-app
podman exec eurogrid-garage /garage bucket allow --read --write --owner eurogrid-bronze --key eurogrid-app
```

`admin_token` dan `metrics_token` di `infra/garage/garage.toml` perlu diisi nilai
acak sendiri sebelum cluster dipakai bersama.

## Prefect

Deployment harian `bronze-daily/production`:

- Flow `flows/bronze_daily.py` dengan empat task ingest: `public_power`, `price`,
  `weather`, dan `entsoe_load`.
- Task `publish-bronze-iceberg` menulis ulang tabel Bronze di Garage.
- Task `sync-bronze-garage` menyalin batch mentah ke bucket `eurogrid-bronze`.
- Task `trigger-silver` memicu run `silver-daily/production` tepat setelah tabel
  Bronze terbit, tanpa menunggu hasilnya.
- Deployment `silver-daily/production` sengaja tidak punya cron sendiri.
- Deployment `stream-publish/hourly` berjalan tiap jam, mengangkat parquet
  stream ke Bronze, lalu memicu Silver untuk dataset stream.
- Work pool `eurogrid-pool` tipe process, jadwal Bronze cron `0 5 * * *` zona
  `Europe/Berlin`, parameter bawaan `days=7` (tujuh hari bergulir sampai kemarin).

```bash
make prefect-up       # nyalakan server dan worker
make prefect-deploy   # daftarkan ulang deployment dari prefect.yaml
make prefect-run      # jalankan satu run sekarang
make prefect-logs     # ikuti log worker
```

Hasil run terlihat di http://localhost:4200. Menjalankan rentang yang sama dua
kali tidak membuat batch baru karena nama batch ditentukan checksum isi respons.
Penjelasan tab UI ada di [`prefect.md`](prefect.md).

Server Prefect menyimpan metadata di SQLite pada volume `prefect-data`. Worker
berjalan sebagai root di dalam container rootless, jadi berkas di `data/` tetap
dimiliki user host.

## Redpanda

Broker stream untuk lapisan stream (F-04 dan F-05). Topic dibuat otomatis oleh
service `redpanda-topics` setiap kali stack dinyalakan:

- `eurogrid.events`, 3 partisi, replica 1
- `eurogrid.events.dlq`, tempat event rusak atau terlambat
- `entsoe.actual_load`, dipakai streaming beban aktual

```bash
make redpanda-up       # nyalakan broker dan buat topic
make redpanda-topics   # buat topic manual
make redpanda-list     # daftar topic
```

Klien di dalam container memakai `redpanda:9092`, klien di host memakai
`localhost:9092`.

## Streaming

Producer dan consumer berjalan sebagai service terpisah dan memakai broker
Redpanda yang sama dengan blueprint di atas. Producer menarik beban aktual
ENTSO-E tiap `ENTSOE_POLLING_INTERVAL` detik, consumer menulis parquet ke
`data/bronze/entsoe_actual_load/`.

```bash
make streaming-build   # bangun image setelah kode berubah
make streaming-up      # nyalakan Redpanda, topik, producer, consumer
make streaming-logs    # ikuti log keduanya
make streaming-down    # hentikan producer dan consumer
make stream-publish    # terbitkan event stream ke Bronze, Silver, lalu Gold
```

Perilaku consumer:

- Dedup berdasarkan `event_id` disimpan di SQLite
  `data/checkpoints/entsoe_actual_load/state.sqlite`, jadi bertahan setelah
  restart. Catatan lebih tua dari `ENTSOE_DEDUP_RETENTION_HOURS` dibuang.
- Watermark 15 menit (`ENTSOE_WATERMARK_MINUTES`). Event yang lebih tua dari
  watermark dikurangi toleransi tetap ditulis, tetapi `metadata.late` diisi
  `true` agar bisa diperiksa atau difilter.
- Event tanpa kolom wajib, negara tidak dikenal, atau JSON rusak dikirim ke
  `eurogrid.events.dlq` beserta `reason`, `failed_at`, dan isi record.
- Offset Kafka di-commit manual setelah parquet selesai ditulis, sehingga
  restart tidak kehilangan batch yang masih di memori. Semantiknya
  at-least-once: crash tepat setelah tulis berkas sebelum catat dedup dapat
  menghasilkan satu baris ganda, bukan kehilangan data.

Variabel lingkungan yang dibaca (`REDPANDA_BROKERS`, `REDPANDA_STREAM_TOPIC`,
`REDPANDA_GROUP_ID`, `REDPANDA_DLQ_TOPIC`, `ENTSOE_WATERMARK_MINUTES`,
`ENTSOE_DEDUP_RETENTION_HOURS`) sudah diisi di `compose.yaml`, nilai bawaannya
ada di `.env.example`. Smoke test broker:

```bash
uv run --extra streaming python scripts/redpanda_smoke.py
```

Redpanda memakai protokol Kafka, jadi kliennya tetap pustaka `kafka-python-ng`.

### Jembatan stream ke Gold

Parquet stream tidak dibaca langsung oleh Trino. `make stream-publish` membaca
parquet, lalu menerbitkan dua tabel:

- `bronze.entsoe_actual_load_stream`, grain per `event_id`.
- `silver.entsoe_actual_load_stream`, sudah lolos aturan kualitas dan dipetakan
  ke kolom batch.

Hanya `DE_LU` yang diterbitkan. Berkas parquet kosong atau rusak dilewati agar
satu berkas gagal tidak menghentikan run.

```bash
make stream-publish   # jalankan manual
```

Deployment Prefect `stream-publish/hourly` menjalankan langkah yang sama setiap
jam, lalu memicu `gold-daily` dengan `run_ml=false`. Gold menggabungkan Silver
stream dengan beban batch, menyaring `country=de`, dan menyamakan `series_id`
kosong menjadi `"1"`. Dashboard menampilkan hasilnya pada grafik "Rekonsiliasi
beban". Bukti ada di
[`docs/evidence/2026-11-30-stream-batch-bridge.md`](docs/evidence/2026-11-30-stream-batch-bridge.md).

## Trino

Trino 484 membaca tabel Iceberg langsung dari katalog REST, berkas data di
Garage. Katalog bernama `iceberg`.

```bash
make trino-up
make trino-query Q="SELECT count(*) FROM bronze.energy_charts_price"
```

Konfigurasi ada di `infra/trino/etc/`, termasuk `catalog/iceberg.properties`
yang membaca kredensial Garage dari variabel lingkungan.

## Monitoring

Prometheus dan Grafana untuk metrik (F-14, milik Nad). Prometheus menjaring
dirinya sendiri, Redpanda, Grafana, node exporter, exporter aplikasi, dan
alertmanager, semuanya di `infra/prometheus/prometheus.yml`. Grafana mendapat
datasource Prometheus otomatis lewat provisioning.

```bash
make monitoring-up     # nyalakan Prometheus dan Grafana
```

## MLflow

MLflow dipakai Jim untuk pelacakan eksperimen (F-11). Backend store di Postgres
(database `mlflow`), artefak di volume `mlflow-data`. Jim cukup menunjuk
`MLFLOW_TRACKING_URI=http://localhost:5000` (sudah ada di `.env.example`).

## Dashboard

Dashboard F-13 memakai Streamlit dan Plotly, bukan Metabase. Alasannya ada di
ADR-06 pada [`docs/architecture.md`](docs/architecture.md): Streamlit tidak
memerlukan driver JDBC tambahan dan cukup untuk empat metrik bisnis. Metabase
tetap ada di stack, tetapi tidak dipakai untuk F-13.

```bash
make dashboard-up      # container, http://127.0.0.1:8501
make dashboard-local   # jalankan di host, Trino di localhost:8081
```

Prasyarat: tabel Gold sudah terbit (`make publish-gold`) dan Trino hidup.
Dashboard menampilkan harga rata-rata harian, beban puncak, porsi energi
terbarukan, galat prediksi, indikator freshness, dan empat grafik. Filter yang
tersedia: rentang tanggal, negara, dan zona harga. Data disegarkan otomatis
setiap 60 detik.

Variabel lingkungan: `TRINO_HOST`, `TRINO_PORT`, `TRINO_CATALOG`,
`TRINO_SCHEMA`, dan `DASHBOARD_REFRESH_SECONDS`. Di dalam compose, host diisi
`trino`.

## API

API baca Gold memakai FastAPI, JWT HS256, dan tiga peran: `viewer`, `operator`,
dan `admin`. Dokumentasi interaktif ada di http://127.0.0.1:8000/docs dan skema
OpenAPI di `/openapi.json`.

```bash
make api-up      # container, http://127.0.0.1:8000
make api-local   # jalankan di host, Trino di localhost:8081
```

Tanpa `EUROGRID_API_USERS`, API memakai akun demo `viewer`, `operator`, dan
`admin` dengan kata sandi sama dengan nama akun. Akun demo hanya untuk localhost.
Untuk akun sendiri, buat entri dengan:

```bash
uv run eurogrid hash-password --username nadia --role operator
# tempel keluarannya ke EUROGRID_API_USERS=nama:hash:peran,...
```

Ambil token lalu panggil endpoint:

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"viewer","password":"viewer"}' | jq -r .access_token)

curl -s "http://127.0.0.1:8000/v1/price/daily?start=2026-11-16&end=2026-11-22" \
  -H "Authorization: Bearer $TOKEN"
```

| Endpoint | Peran | Isi |
| --- | --- | --- |
| `POST /auth/token` | publik | Tukar nama akun dan kata sandi menjadi token |
| `GET /v1/mix/hourly` | semua | Bauran pembangkitan per jam |
| `GET /v1/price/daily` | semua | Ringkasan harga harian per zona |
| `GET /v1/predictions` | semua | Prediksi model versus beban aktual |
| `GET /v1/me` | semua | Identitas dan peran dari token |
| `GET /v1/admin/audit` | admin | Audit log terakhir |

Tanggal salah menghasilkan 422 dengan pesan jelas, sedangkan gangguan Trino
menghasilkan 503. Token berlaku `API_TOKEN_TTL_MINUTES` menit, bawaan 60. Audit
ditulis ke `data/audit/api.jsonl` untuk login berhasil, login gagal, akses admin,
dan query gagal. Rate limit belum dipakai.

## Backup dan restore

F-17, milik Platform. Backup konsisten, penulis dihentikan sejenak, berisi
`pg_dump` ketiga database (`iceberg`, `mlflow`, `metabase`), tar volume Garage,
artefak MLflow, dan state Prefect, ditulis ke `~/Backups/eurogrid/<timestamp UTC>`:

```bash
make backup                          # buat backup
make restore-verify SRC=<dir>        # rehearsal restore non-destruktif
```

`restore-verify` mengembalikan dump ke database scratch, membandingkan checksum
tiap tabel, mengekstrak tar dan membandingkannya dengan volume live, lalu
memeriksa integritas SQLite Garage dan Prefect. Volume dan database live tidak
diubah.

Restore penuh yang destruktif menghentikan stack, mengosongkan database dan
volume, lalu mengisi ulang dari backup:

```bash
CONFIRM=yes scripts/restore.sh <dir> --force
```

Uji 29 November 2026 menyelesaikan restore dalam 88 detik sampai Trino siap.
RPO terukur 0 untuk snapshot tanpa penulisan baru. Isi Gold identik setelah
restore, dan `publish-gold` ulang tidak menggandakan baris. Rincian ada di
[`docs/evidence/2026-11-29-restore-rto-rpo.md`](docs/evidence/2026-11-29-restore-rto-rpo.md).

Perintah destruktif ini menghapus database dan volume live. Pastikan rehearsal
lolos dan backup berada di disk berbeda. Redpanda, alert, dan monitoring belum
termasuk backup.

## Iceberg

Katalog Iceberg REST memakai `org.apache.iceberg.jdbc.JdbcCatalog` dengan
metadata di Postgres dan berkas data di Garage.

```bash
uv run --extra iceberg python scripts/iceberg_smoke.py
uv run --extra iceberg python scripts/iceberg_smoke.py --drop
make publish-iceberg
uv run --extra iceberg eurogrid publish-iceberg --table entsoe_actual_load
```

Perintah publish menggabungkan semua batch lokal untuk satu dataset, membuang
duplikat berdasarkan `series_id` dan `timestamp_utc`, lalu menulis ulang tabel
secara penuh. Hasilnya sama untuk masukan yang sama, jadi aman dijalankan
berulang.

## Ingest dari CLI

```bash
uv run eurogrid ingest-energy-charts \
  --dataset public_power --country de \
  --start 2026-11-02 --end 2026-11-08

uv run eurogrid ingest-energy-charts \
  --dataset price --bzn DE-LU \
  --start 2026-11-02 --end 2026-11-08

uv run eurogrid ingest-weather \
  --location berlin --latitude 52.52 --longitude 13.41 \
  --start 2026-11-02 --end 2026-11-08

uv run eurogrid ingest-entsoe \
  --dataset actual_load --bzn 10Y1001A1001A82H \
  --start 2026-11-02 --end 2026-11-08
```

Keluaran perintah berupa JSON berisi `batch_id`, `path`, `created`, `row_count`,
dan `checksum_sha256`. Token ENTSO-E tidak pernah ditulis ke metadata batch,
nilainya diganti `***`.

## Layout Bronze

Batch mentah di mesin lokal dan salinannya di Garage:

```
data/bronze/<source>/<dataset>/<partition>/batch_id=<checksum>/
  raw.json        respons asli, diserialisasi deterministik
  data.parquet    tabel panjang: timestamp_utc, series_id, value, unit, metadata
  metadata.json   batch_id, checksum, parameter request, lisensi, jumlah baris

s3://eurogrid-bronze/bronze/<source>/<dataset>/<partition>/batch_id=<checksum>/
```

Tabel Iceberg di Garage:

```
s3://eurogrid-warehouse/bronze/<source>_<dataset>/
  data/
  metadata/
```

Metadata sumber seperti `timezone`, `resolution`, `license`, `available_from`,
dan `available_until` disimpan bersama data untuk provenance dan lineage.

## Cara mengecek hasil

```bash
make list                                          # semua batch tersimpan
uv run eurogrid list --json
uv run eurogrid show --dataset price --limit 8
uv run eurogrid show --dataset weather_hourly --series temperature_2m --limit 8
uv run eurogrid show --dataset actual_load --limit 8
cat data/bronze/energy_charts/public_power/country=de/batch_id=*/metadata.json
```

Membaca tabel Iceberg lewat PyIceberg:

```bash
uv run --extra iceberg python - <<'PY'
from eurogrid.config import load_settings
from eurogrid.bronze.warehouse import build_catalog

catalog = build_catalog(load_settings())
print(catalog.list_tables("bronze"))
print(catalog.load_table("bronze.entsoe_actual_load").scan().to_arrow().num_rows)
PY
```

Uji otomatis dijalankan dengan `make test`. Dokumen PDF dibangun ulang dengan
`make docs`.

## Sumber Data

| Sumber | Data | Lisensi | Catatan |
| --- | --- | --- | --- |
| Energy-Charts API v2 | Pembangkitan, harga, aliran lintas negara | CC BY 4.0 untuk data yang dipakai, atribusi energy-charts.info | Lisensi harga berbeda per zona. DE-LU memakai CC BY 4.0 dari Bundesnetzagentur dan SMARD. |
| Open-Meteo Historical Weather | Suhu, angin, radiasi, presipitasi | CC BY 4.0, non-komersial, atribusi Open-Meteo.com | Batas gratis 10.000 panggilan per hari, 5.000 per jam, 600 per menit. |
| ENTSO-E Transparency Platform | Beban aktual per bidding zone | Atribusi ENTSO-E, tunduk pada syarat penggunaan platform | Token aktif. Dataset yang dipakai `actual_load`, documentType A65, processType A16. |

Rincian kontrak data ada di [`docs/data-contract.md`](docs/data-contract.md).

## Dokumen

| Dokumen | Isi |
| --- | --- |
| [`docs/PRD.md`](docs/PRD.md) | Product requirements, kebutuhan F-01 sampai F-18, roadmap |
| [`docs/PRD.pdf`](docs/PRD.pdf) | Versi PDF dari PRD |
| [`docs/TEAM.pdf`](docs/TEAM.pdf) | Pembagian peran Ian, Nad, Jim, El, RACI, milestone |
| [`docs/architecture.md`](docs/architecture.md) | Arsitektur target, ADR-01 sampai ADR-05, batas resource |
| [`docs/data-contract.md`](docs/data-contract.md) | Kontrak data dan envelope stream |
| [`prefect.md`](prefect.md) | Penjelasan tab UI Prefect dan perintah cepat |
| [`docs/demo-script.md`](docs/demo-script.md) | Urutan demo lima menit untuk presentasi dan video |
| [`docs/evidence/`](docs/evidence/) | Bukti pengujian dan hasil ingest |

## Tim

Kelompok 3: Ian (Platform dan Storage), Nad (Kualitas Data dan Governance),
Jim (Analitik dan Machine Learning), El (Serving, Stream, dan Keamanan).
Rincian peran, RACI, dan milestone ada di [`docs/TEAM.pdf`](docs/TEAM.pdf).

## Langkah berikutnya

Rencana selanjutnya ada di [`docs/laporan.md`](docs/laporan.md) bagian 13.

## Lisensi

Kode di repositori ini memakai lisensi MIT, lihat [`LICENSE`](LICENSE). Data
pihak ketiga tetap tunduk pada lisensi masing-masing sumber di tabel di atas.
