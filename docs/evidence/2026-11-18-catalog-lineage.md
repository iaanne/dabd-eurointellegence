# Bukti F-09: Katalog metadata dan lineage

Tanggal: 2026-11-18
Branch: `nad`
Lingkungan: Docker Compose `eurogrid`, Python 3.12.12.

## 1. Katalog dataset

Berkas: `docs/catalog/datasets.yaml` (8 dataset, 4 Bronze + 4 Silver).

Isi tiap entri: `layer`, `source`, `owner`, `description`, `grain`,
`business_key`, `retention_days`, `refresh`, `license`, dan `quality_gate`
untuk Silver.

| Layer | Pemilik | Jumlah | Retensi |
| --- | --- | ---: | --- |
| Bronze | Ian | 4 | selama proyek |
| Silver | Nad | 4 | 365 hari |

Pembacaan dan pemeriksaan ada di `src/eurogrid/catalog.py`. Hasil pencocokan
dengan katalog Iceberg yang sebenarnya:

```text
katalog: 8 dataset | iceberg: 16 tabel
hilang di Iceberg: tidak ada
tanpa metadata: tidak ada
pemilik: {'Ian': 4, 'Nad': 4}
```

Enam belas tabel itu termasuk tabel bantu `_quarantine` dan `_quality_report`
yang mengikuti metadata dataset induknya.

## 2. Layanan Marquez

Ditambahkan ke `compose.yaml`:

| Layanan | Image | Port host |
| --- | --- | --- |
| `marquez-db` | `postgres:16` | tidak diekspos |
| `marquez` | `marquezproject/marquez:0.51.1` | 127.0.0.1:5001 |
| `marquez-web` | `marquezproject/marquez-web:0.51.1` | 127.0.0.1:3002 |

API: `http://localhost:5001/api/v1/...`, UI: `http://localhost:3002`.

## 3. Event OpenLineage

`src/eurogrid/lineage.py` mengirim `START` dan `COMPLETE` ke
`POST /api/v1/lineage`. Bila `OPENLINEAGE_URL` kosong, pengiriman menjadi
no-op sehingga flow tetap jalan tanpa Marquez.

* Flow Bronze mengirim job `bronze.publish` dengan masukan
  `source.entsoe-api.actual_load`, `source.energy-charts-api.price`,
  `source.energy-charts-api.public_power`, `source.open-meteo-api.weather_hourly`
  dan keluaran empat tabel Bronze.
* Flow Silver mengirim satu job per dataset, misalnya
  `silver.entsoe_actual_load`, dengan masukan `bronze.entsoe_actual_load` dan
  keluaran tabel Silver beserta karantina dan laporan mutunya.

Worker Prefect memakai `OPENLINEAGE_URL=http://marquez:5000`; host memakai
`http://localhost:5001` dari `.env`.

## 4. Bukti jalur lineage

Kueri `GET /api/v1/lineage?nodeId=dataset:eurogrid:silver.entsoe_actual_load&depth=3`
menghasilkan rantai:

```text
dataset:source.entsoe-api.actual_load
  -> job:bronze.publish
  -> dataset:bronze.entsoe_actual_load
  -> job:silver.entsoe_actual_load
  -> dataset:silver.entsoe_actual_load
  -> dataset:silver.entsoe_actual_load_quarantine
  -> dataset:silver.entsoe_actual_load_quality_report
```

Job yang terdaftar di namespace `eurogrid`: `bronze.publish`,
`silver.entsoe_actual_load`, `silver.energy_charts_price`,
`silver.energy_charts_public_power`, `silver.open_meteo_weather_hourly`.

## 5. Kesalahan yang ditemukan dan diperbaiki

Percobaan pertama memakai satu `runId` untuk keempat job Silver. Marquez
mengaitkan seluruh output run itu ke setiap job, sehingga
`silver.energy_charts_price` tampak memproduksi `silver.entsoe_actual_load`.
Perbaikannya: `runId` lineage diturunkan per dataset
(`{quality_run_id}-{nama dataset}`).

Percobaan pertama juga ditolak Marquez (HTTP 422) karena facet `jobType`
tidak memuat `integration` dan `processingType`. Facet itu dihapus.

## 6. Tes

```text
.\.venv\Scripts\python.exe -m pytest -q
60 passed
```

Tes baru di `tests/test_catalog_lineage.py` (13):
katalog lengkap, retensi sesuai arsitektur, pemilik per dataset, katalog ganda,
pemilik kosong, layer tidak dikenal, kolom wajib kurang, pencocokan dengan tabel
Iceberg, bentuk event OpenLineage, `runId` deterministik, lineage mati tanpa
URL, pengiriman ke Marquez (mock), dan kegagalan Marquez yang tidak melempar.

Tambahan di `tests/test_prefect_yaml.py`: parameter pada `prefect.yaml` harus
benar-benar diterima fungsi flow-nya.

## 7. Berkas yang diubah atau ditambahkan

* `compose.yaml` — tiga layanan Marquez, volume `marquez-db-data`, env lineage di worker
* `.env`, `.env.example` — `OPENLINEAGE_URL`, `OPENLINEAGE_NAMESPACE`
* `docs/catalog/datasets.yaml` — katalog 8 dataset
* `src/eurogrid/catalog.py` — pembaca dan pemeriksa katalog
* `src/eurogrid/lineage.py` — pengirim event OpenLineage
* `src/eurogrid/silver/warehouse.py` — kirim lineage per dataset
* `flows/bronze_daily.py` — task `emit-bronze-lineage`
* `tests/test_catalog_lineage.py`, `tests/test_prefect_yaml.py`

## 8. Yang belum

* Kolom `columns` di katalog baru diisi untuk layer Bronze; tabel Silver memakai
  kolom Bronze ditambah `quality_status`, `quality_run_id`, `validated_at`,
  `unit_source`.
* Marquez belum diamankan dengan autentikasi karena hanya mendengarkan di
  `127.0.0.1`.

## 9. Pembaruan 2026-11-29: lineage sampai Gold

Gold dari Jim sudah masuk, jadi rantai lineage tidak lagi berhenti di Silver.

Setelah `gold-daily` dijalankan, Marquez memuat job `gold.publish` dan rantai
penuh dari sumber sampai Gold:

```text
source.energy-charts-api.public_power
  -> job:bronze.publish
  -> dataset:bronze.energy_charts_public_power
  -> job:silver.energy_charts_public_power
  -> dataset:silver.energy_charts_public_power
  -> job:gold.publish
  -> dataset:gold.mart_hourly_mix
```

Angka saat pemeriksaan lineage (sebelum dua entri stream ditambahkan):

```text
katalog: 12 dataset (4 Bronze, 4 Silver, 4 Gold)
iceberg: 20 tabel
hilang di Iceberg: tidak ada
tanpa metadata: tidak ada
pemilik: Ian 4, Nad 4, Jim 4
job Marquez: bronze.publish, silver.entsoe_actual_load,
  silver.energy_charts_price, silver.energy_charts_public_power,
  silver.open_meteo_weather_hourly, gold.publish
dataset Marquez: 24 di namespace eurogrid
```

Percobaan pertama `gold-daily` dengan `run_ml=true` gagal:
`ModuleNotFoundError: No module named 'sklearn'`, karena image worker yang sedang
berjalan dibangun sebelum `scikit-learn` masuk ke dependensi. Setelah image
worker dibangun ulang (`docker compose build prefect-worker`, lalu `up -d`),
run yang sama selesai dan menerbitkan `gold.ml_load_predictions`, sehingga
pemeriksaan katalog bersih.

Catatan: artefak model ditulis ke `data/models` relatif terhadap direktori kerja
di dalam container (`/app/data/models`), bukan ke volume `/data`. Artefak itu
hilang saat container dibuat ulang, walaupun prediksinya sudah masuk Iceberg.

Tangkapan layar UI Marquez untuk lineage `gold.mart_hourly_mix` (depth 2):
`docs/evidence/2026-11-29-lineage-gold.png`.

## 10. Jalur stream dan tabelnya

Consumer Redpanda menulis Parquet ke `data/bronze/entsoe_actual_load`. Perintah
`eurogrid stream-publish` (`src/eurogrid/streaming/sink.py`) membaca Parquet itu
dan menerbitkan dua tabel Iceberg, jadi katalog tidak hanya mencatat rencana:

| Tabel | Isi | Kunci idempoten |
| --- | --- | --- |
| `bronze.entsoe_actual_load_stream` | event yang lolos validasi consumer (field wajib, negara, unit) | `event_id` |
| `silver.entsoe_actual_load_stream` | event yang lolos aturan `entsoe_actual_load` (rentang nilai, unit, duplikat) | `series_id` + `timestamp_utc` |

Hasil pemeriksaan setelah kedua tabel dibuat dan diisi dari 300 event stream:

```text
bronze.entsoe_actual_load_stream: 300 baris
silver.entsoe_actual_load_stream: 300 baris
katalog: 14 dataset | iceberg: 22 tabel
hilang di Iceberg: tidak ada
tanpa metadata: tidak ada
pemilik: El 2, Ian 4, Nad 4, Jim 4
```

Kolom `metadata` (map di Parquet) dipecah menjadi kolom `series_id` dan
`bidding_zone` supaya tabel Iceberg tidak memakai tipe map. Perintahnya juga
tersedia sebagai `make stream-publish`.

Catatan lama bahwa tabel stream belum ada sudah tidak berlaku; catatan di kepala
`docs/catalog/datasets.yaml` sekarang menjelaskan alur Parquet ke Iceberg.


