# Jembatan stream ke Gold: sink Iceberg dan grafik rekonsiliasi

Tanggal: 29 November 2026. Dijalankan di mesin pengembang dengan Podman,
Redpanda, Trino, dan Iceberg di Garage.

## Yang dibangun

| Bagian | Berkas | Isi |
| --- | --- | --- |
| Sink stream | `src/eurogrid/streaming/sink.py` | Baca parquet, tulis Bronze event dan Silver tervalidasi |
| Gold | `src/eurogrid/gold/warehouse.py` | Gabungkan beban batch dan stream, filter `country=de`, series kosong menjadi `"1"` |
| Flow | `flows/stream_publish.py`, `prefect.yaml` | Deployment `stream-publish/hourly`, cron `0 * * * *` |
| CLI | `src/eurogrid/cli.py`, `Makefile` | `eurogrid stream-publish`, `make stream-publish` |
| Katalog | `docs/catalog/datasets.yaml` | Dua entri stream, total 14 dataset |
| Dashboard | `src/eurogrid/dashboard/queries.py`, `app.py` | Grafik rekonsiliasi beban |
| Tes | `tests/test_stream_sink.py`, `tests/test_gold_stream_merge.py` | Pemetaan, dedup, filter negara, berkas rusak |

## Alur

```text
parquet consumer
  -> stream-publish
       -> bronze.entsoe_actual_load_stream   (grain event_id)
       -> silver.entsoe_actual_load_stream   (tervalidasi, kolom batch)
  -> gold-daily (run_ml=false)
       -> gold.mart_forecast_features.entsoe_load_mw
  -> dashboard rekonsiliasi
```

Hanya `DE_LU` yang diterbitkan. Parquet kosong atau rusak dilewati. Silver
dibangun dari seluruh isi Bronze yang belum ada di Silver, sehingga kegagalan
penulisan Silver pada run sebelumnya bisa dipulihkan.

## Hasil uji

Data parquet saat uji: 3.231 berkas, termasuk 2 berkas 0 byte. Berkas kosong
dilewati.

```text
Bronze baru : 707 event
Silver baru : 707 baris
Karantina   : 0
Berkas gagal: 0
Durasi      : 3 detik
```

Menjalankan ulang perintah yang sama:

```text
Bronze baru : 0
Silver baru : 0
Berkas gagal: 0
```

Tabel Bronze memakai skema event:

```text
event_id, source, dataset, country_code, event_time, ingestion_time,
value, unit, series_id, bidding_zone
```

Isi Silver hanya `de`, sebanyak 707 baris. Rentang event 14 sampai 28 November.

## Gold

Setelah `publish-gold`:

```text
total 215 jam, entsoe_load_mw terisi 215
```

Contoh:

```text
timestamp_utc             target_load_mw   entsoe_load_mw
2026-11-03 00:00:00 UTC   48207.175        48696.0563575
2026-11-03 01:00:00 UTC   48394.15         48867.905770000005
2026-11-03 02:00:00 UTC   48099.35         48569.35961
```

Untuk 14 sampai 22 November, seluruh 215 jam memiliki nilai rekonsiliasi.
Data batch mengisi jam sebelum 14 November; data stream mengisi irisan 14
sampai 22 November.

## Prefect

Deployment `stream-publish/production` terdaftar dan run manual selesai:

```text
stream-publish  vague-hoatzin  COMPLETED
```

Deployment lama `stream-consolidate/production` dihapus agar jadwal lama tidak
mencari berkas flow yang sudah tidak ada.

## Dashboard

Grafik rekonsiliasi memakai query Gold nomor 7:

![Grafik rekonsiliasi](images/2026-11-29-dashboard-reconciliation-chart.png)

## Uji otomatis

```text
uv run pytest
161 passed
```

Tes baru mencakup berkas parquet 0 byte, berkas rusak, filter hanya DE_LU,
fallback `series_id`, pemilihan ingestion terbaru, filter negara di Gold, dan
penggabungan stream di atas batch.

## Batasan

- Hanya `DE_LU` yang masuk Gold.
- Tabel stream bertambah secara append; belum ada retensi atau compaction.
- Silver stream belum menulis tabel karantina dan laporan mutu terpisah.
- Gold dibangun ulang penuh tiap jam, tetapi tanpa training atau inference.
- Sink ini menggantikan `consolidate.py` versi sebelumnya yang memakai skema
  batch di Bronze.
