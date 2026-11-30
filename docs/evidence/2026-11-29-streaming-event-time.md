# F-04 dan F-05: event-time, dedup persisten, DLQ, dan commit manual

Tanggal: 29 November 2026. Dijalankan di mesin pengembang dengan Redpanda
`v26.2.7`, topik uji `entsoe.actual_load.e2e`, dan consumer Python di host.

## Yang dibangun

| Bagian | Berkas | Isi |
| --- | --- | --- |
| State persisten | `src/eurogrid/streaming/common/state.py` | Dedup `event_id` dan watermark per topik di SQLite |
| Consumer | `src/eurogrid/streaming/consumers/entsoe_consumer.py` | Klasifikasi event, DLQ, watermark, commit manual, tulis parquet atomik |
| Compose | `compose.yaml` | `REDPANDA_DLQ_TOPIC`, `ENTSOE_WATERMARK_MINUTES`, `ENTSOE_DEDUP_RETENTION_HOURS` |
| Tes | `tests/test_streaming_state.py`, `tests/test_entsoe_consumer.py` | Lima belas tes baru |

## Kebijakan yang diterapkan

| Kasus | Perilaku |
| --- | --- |
| Event duplikat | Dibuang berdasarkan `event_id` di SQLite, bertahan setelah restart |
| Event lebih tua dari watermark dikurangi 15 menit | Tetap ditulis, `metadata.late` diisi `true` |
| Kolom wajib hilang, negara tidak dikenal, waktu tidak valid | Dikirim ke `eurogrid.events.dlq` dengan `reason` |
| JSON rusak atau bukan objek | Dikirim ke DLQ dengan `reason=malformed_json` dan potongan `raw` |
| Offset Kafka | Commit manual setelah parquet selesai ditulis |
| Tulis parquet | Berkas sementara lalu `os.replace`, supaya tidak ada berkas separuh |

## Uji langsung

Topik uji `entsoe.actual_load.e2e`, consumer group `eurogrid-e2e-r1`, direktori
Bronze dan checkpoint di `/tmp/opencode/stream-e2e`. Batch size 10 dan flush
interval 3 detik agar cepat terlihat.

Tujuh pesan dikirim berurutan:

| Event | `event_time` | Isi | Hasil |
| --- | --- | --- | --- |
| `a-1` | 12:00 | valid | ditulis |
| `a-1` | 12:00 | duplikat | dibuang |
| `b-1` | 12:30 | valid | ditulis, watermark naik |
| `c-1` | 12:05 | valid tetapi terlambat | ditulis, `late=true` |
| `d-1` | 12:20 | `unit` kosong | DLQ, `missing_unit` |
| bytes | - | `ini bukan json` | DLQ, `malformed_json` |
| `e-1` | 12:45 | valid | ditulis |

Isi parquet setelah flush pertama:

```text
a-1 2026-11-29T12:00:00+00:00 50000.0 late=false
b-1 2026-11-29T12:30:00+00:00 51000.0 late=false
c-1 2026-11-29T12:05:00+00:00 52000.0 late=true
e-1 2026-11-29T12:45:00+00:00 54000.0 late=false
```

Isi DLQ:

```text
missing_unit     d-1  DE_LU
malformed_json   -    -
```

Log consumer mencatat event terlambat dan dua pengiriman DLQ:

```text
Event terlambat diterima: event_id=c-1 event_time=2026-11-29T12:05:00Z
Event dikirim ke DLQ: reason=missing_unit event_id=d-1
Event dikirim ke DLQ: reason=malformed_json event_id=None
Flushed 4 rows → /tmp/opencode/stream-e2e/bronze/country_code=DE_LU/part-...parquet
```

## Uji restart

Consumer dihentikan, lalu offset group diperiksa:

```text
GROUP                  eurogrid-e2e-r1
STATE                  Stable
TOTAL-LAG              0
TOPIC                   PARTITION  CURRENT-OFFSET  LOG-END-OFFSET  LAG
entsoe.actual_load.e2e  2          7               7               0
```

Tujuh pesan sudah di-commit. Selagi consumer mati, dikirim ulang `b-1` dan event
baru `f-1` pukul 12:50. Setelah consumer dinyalakan lagi dengan group dan
checkpoint yang sama:

```text
Flushed 1 rows → /tmp/opencode/stream-e2e/bronze/country_code=DE_LU/part-...parquet
```

Hasil akhir berisi lima baris unik: `a-1`, `b-1`, `c-1`, `e-1`, dan `f-1`.
`b-1` tidak muncul dua kali, `f-1` tidak hilang. Ini membuktikan dedup bertahan
setelah restart dan commit manual tidak melewatkan pesan yang belum ditulis.

## Uji otomatis

```text
uv run pytest
148 passed in 4.18s
```

Lima belas tes baru mencakup dedup lintas instance, watermark yang hanya maju,
pembersihan catatan lama, parsing payload rusak, alasan penolakan, klasifikasi
duplikat dan terlambat, penandaan metadata, penulisan parquet tanpa berkas
sementara, pengiriman DLQ, dan urutan tulis lalu commit.

## Batasan

- Semantiknya at-least-once. Crash tepat setelah parquet ditulis tetapi sebelum
  dedup dicatat dapat menghasilkan satu baris ganda, bukan kehilangan data.
- Event terlambat ditandai, bukan dibuang. Ini keputusan tertulis agar data beban
  historis tidak hilang.
- Streaming masih satu dataset, `entsoe.actual_load`. Tiga dataset lain belum
  dialirkan lewat broker.
- Uji ini memakai topik terpisah dan consumer di host. Bukti untuk container
  `streaming-consumer` mengikuti konfigurasi yang sama di `compose.yaml`.
