# Laporan Proyek DABD: EuroGrid Intelligence

Platform data kelistrikan Eropa untuk tugas besar mata kuliah. Dokumen ini
merangkum kondisi implementasi per 7 Desember 2026. Sebelas pull request sudah
tergabung, ditambah pekerjaan NL dan model 24 jam yang di-commit langsung ke
`main`.

## 1. Ringkasan

EuroGrid menarik data pembangkitan, beban, harga, dan cuaca dari tiga penyedia
terbuka, menyimpannya sebagai lakehouse, lalu menyajikannya lewat Trino. Empat
dataset batch aktif: pembangkitan per jenis, harga DE-LU dan NL, beban aktual
DE-LU dan NL, serta cuaca Berlin dan Amsterdam per jam. Satu dataset stream,
`entsoe.actual_load`, berjalan lewat Redpanda.

Data mengalir dalam dua jalur:

- Batch harian lewat Prefect, jadwal 05.00 zona Europe/Berlin.
- Streaming beban aktual lewat Redpanda, producer polling tiap 300 detik.

Parquet stream diterbitkan tiap jam ke tabel Bronze event, lalu
divalidasi di Silver dan digabungkan ke Gold. Hasil akhirnya dibaca oleh
dashboard Streamlit dan API FastAPI. Model prakiraan beban dilatih dengan
scikit-learn dan dicatat di MLflow.

## 2. Status saat ini

| Bagian | Status | Keterangan |
| --- | --- | --- |
| Bronze batch | Jalan | Empat dataset dari Energy-Charts, ENTSO-E, Open-Meteo |
| Bronze streaming | Jalan | Satu dataset, dedup persisten, watermark, DLQ |
| Jembatan stream | Jalan | Parquet stream ke Bronze, Silver, dan Gold tiap jam |
| Silver | Jalan | Quality gate, karantina, laporan mutu, lima dataset |
| Gold | Jalan | Tiga mart, tabel prediksi, sebelas query analitik |
| Katalog dan lineage | Jalan | Katalog 14 entri; lineage Gold terbukti di Marquez |
| Metrik dan log | Jalan | Prometheus, Grafana, log JSON |
| Alert | Jalan | Enam aturan; exporter, CPU, job gagal, dan lag stream terbukti |
| ML dan inference | Jalan | Model 1 jam DE dan model 24 jam DE serta NL, artefak, prediksi, payload rusak terdokumentasi |
| Dashboard | Jalan | Streamlit, pilihan Jerman dan Belanda, enam grafik, freshness, refresh 60 detik |
| API | Jalan | FastAPI, JWT, tiga peran, audit log, OpenAPI |
| Backup dan restore | Jalan | Restore destruktif diuji, RTO 88 detik, RPO 0 pada snapshot |
| Tes | Jalan | 168 tes lulus lewat `make test` |

## 3. Arsitektur

```mermaid
flowchart LR
    A[Energy-Charts] --> B[Prefect Bronze flow]
    C[ENTSO-E] --> B
    D[Open-Meteo] --> B
    C --> E[Producer Redpanda]
    E --> F[(Topik entsoe.actual_load)]
    F --> G[Consumer parquet]
    B --> H[(Bronze parquet)]
    G --> S[Stream publish]
    S --> T[(Bronze stream)]
    H --> I[Publish Iceberg]
    T --> I
    I --> J[(Garage S3)]
    J --> K[Trino]
    H --> L[Silver quality gate]
    T --> L
    L --> M[Silver tables]
    M --> N[Katalog dan lineage]
    N --> O[Marquez]
    M --> P[Gold marts]
    P --> K
    K --> Q[Dashboard Streamlit]
    K --> R[API FastAPI]
    I --> U[Prometheus]
    U --> V[Grafana]
    U --> W[Alertmanager]
```

Penjelasan istilah:

- Lakehouse: kumpulan tabel analitik di atas object storage, di sini Garage.
- Bronze, Silver, Gold: lapisan data mentah, tervalidasi, dan siap analisis.
- Quality gate: pemeriksaan otomatis yang menolak atau mengarantina data buruk.
- Stream publish: proses yang mengubah parquet event menjadi tabel Bronze dan Silver.

## 4. Stack dan service

Seluruh stack berjalan lewat Podman Compose dalam satu berkas `compose.yaml`
berisi 24 service.

| Kelompok | Service | Port |
| --- | --- | --- |
| Storage | `garage`, `garage-webui` | 3900, 3903, 3909 |
| Katalog | `postgres`, `iceberg-rest` | 5432, 8181 |
| Orkestrasi | `prefect-server`, `prefect-worker` | 4200 |
| Streaming | `redpanda`, `redpanda-topics`, `streaming-producer`, `streaming-consumer` | 9092, 9644, 38082 |
| Query | `trino` | 8081 |
| ML dan BI | `mlflow`, `metabase` | 5000, 3000 |
| Serving | `dashboard`, `api` | 8501, 8000 |
| Lineage | `marquez-db`, `marquez`, `marquez-web` | 5001, 3002 |
| Observability | `metrics-exporter`, `prometheus`, `alertmanager`, `alert-sink`, `node-exporter`, `grafana` | 9101, 9090, 9093, 8080, 9100, 3001 |

Semua port terikat ke `127.0.0.1`, kecuali Kafka API Redpanda, Garage, Prefect,
dan Iceberg REST yang memang perlu diakses dari host.

Dua puluh tiga layanan yang berjalan terus sudah punya `healthcheck` di compose.
Satu pengecualian adalah `redpanda-topics`, service one-shot yang membuat topic
lalu keluar.

Metabase masih terdaftar di compose, tetapi penyajian utama memakai Streamlit
agar tidak bergantung pada driver Trino tambahan. Keputusan ini tercatat sebagai
ADR-06 di `docs/architecture.md`.

## 5. Status fitur F-01 sampai F-18

| ID | Fitur | Pemilik | Status | Catatan |
| --- | --- | --- | --- | --- |
| F-01 | Deployment dan isolasi service | Ian | Selesai | 24 service, 23 punya healthcheck; `redpanda-topics` one-shot dikecualikan |
| F-02 | Batch dan penjadwalan | Ian | Selesai | Prefect harian, batch idempoten lewat checksum |
| F-03 | Transformasi incremental dan backfill | Jim | Selesai | Backfill 14-16 November dua kali menghasilkan isi identik |
| F-04 | Stream processing | El | Selesai | Satu dataset, lag terpantau, commit manual |
| F-05 | Event-time dan deduplikasi | El | Selesai | Dedup SQLite, watermark 15 menit, DLQ |
| F-06 | Medallion architecture | Ian, Nad | Selesai | Bronze, Silver, dan Gold terisi; stream ikut lewat jembatan stream |
| F-07 | Penyimpanan analitik | Ian | Selesai | Iceberg REST, katalog Postgres, data di Garage |
| F-08 | Quality gate | Nad | Selesai | Lima dataset, karantina, ambang 1 persen |
| F-09 | Metadata dan lineage | Nad | Selesai | Katalog 14 entri dan lineage Gold terbukti di Marquez |
| F-10 | Serving SQL dan API | Jim, El | Selesai | Tiga mart, sebelas query dieksekusi, tiga endpoint baca, OpenAPI |
| F-11 | Dataset ML dan versioning | Jim | Selesai | Model 1 jam untuk DE dan model 24 jam untuk DE serta NL, tercatat di MLflow |
| F-12 | Integrasi inference | Jim | Selesai | 1.008 prediksi 1 jam dan 1.008 prediksi 24 jam |
| F-13 | Dashboard analitik | El | Selesai | Streamlit, empat metrik, enam grafik, filter rentang tanggal, negara/zona, zona waktu tampilan, refresh 60 detik |
| F-14 | Metrik dan log terstruktur | Nad | Selesai | Prometheus, Grafana, log JSON dengan `run_id` |
| F-15 | Alert teruji | Nad | Selesai | Enam aturan; job gagal dan lag stream punya bukti firing/resolved |
| F-16 | Keamanan dan audit | El | Selesai | JWT, tiga peran, PBKDF2, audit JSONL; rate limit belum |
| F-17 | Recovery dan backup | Ian | Selesai | Restore destruktif, RTO 88 detik, RPO 0 pada snapshot |
| F-18 | Tes dan reproducibility | Nad | Selesai | 168 tes lulus |

## 6. Isi lakehouse

Snapshot 7 Desember 2026. Bronze dan Silver memuat seluruh batch lokal, sedangkan
Gold dibatasi 1 sampai 22 November 2026. Keduanya kini memuat DE dan NL.

| Layer | Tabel | Baris | Catatan |
| --- | --- | ---: | --- |
| Bronze | `energy_charts_public_power` | 100.128 | DE dan NL |
| Bronze | `energy_charts_price` | 5.472 | DE-LU dan NL |
| Bronze | `open_meteo_weather_hourly` | 5.472 | Berlin dan Amsterdam |
| Bronze | `entsoe_actual_load` | 5.568 | DE dan NL |
| Bronze | `entsoe_actual_load_stream` | 707 | event unik DE_LU |
| Silver | `energy_charts_public_power` | 100.128 | |
| Silver | `energy_charts_price` | 5.472 | |
| Silver | `open_meteo_weather_hourly` | 5.472 | |
| Silver | `entsoe_actual_load` | 5.568 | |
| Silver | `entsoe_actual_load_stream` | 707 | |
| Gold | `mart_hourly_mix` | 17.983 | DE 10.605, NL 7.378 |
| Gold | `mart_daily_price` | 44 | DE-LU 22, NL 22 |
| Gold | `mart_forecast_features` | 1.032 | DE 505, NL 527 |
| Gold | `mart_forecast_features_24h` | 1.008 | target t+24, DE 505, NL 503 |
| Gold | `ml_load_predictions` | 1.008 | model 1 jam, DE |
| Gold | `ml_load_predictions_day_ahead` | 1.008 | model 24 jam, DE 505, NL 503 |

Data Gold mencakup 1 sampai 22 November 2026. Harga NL tanggal 21 November tidak
tersedia di sumber. Stream mencakup 14 sampai 23 November dengan 707 event unik
DE_LU.

## 7. Alur batch dan streaming

Batch:

- Deployment `bronze-daily/production`, cron `0 5 * * *` Europe/Berlin.
- Empat task ingest, lalu `publish-bronze-iceberg` dan `sync-bronze-garage`.
- Setelah publish, `trigger-silver` memicu `silver-daily/production`.
- Silver tidak punya cron sendiri dan memicu `gold-daily/production` bila tidak
  ada dataset yang `blocked`.
- Gold membangun tiga mart dan menjalankan batch inference.

Streaming:

- `streaming-producer` polling ENTSO-E tiap 300 detik untuk DE_LU, NL, GB.
- Event dikirim ke topik `entsoe.actual_load`.
- Consumer memakai dedup SQLite, watermark 15 menit, DLQ, dan commit offset
  manual setelah parquet selesai ditulis.
- `stream-publish/hourly` berjalan tiap jam, membaca parquet stream, menulis
  `bronze.entsoe_actual_load_stream` dengan grain per event dan
  `silver.entsoe_actual_load_stream` tervalidasi, lalu memicu Gold dengan
  `run_ml=false`.
- Jembatan memproses DE_LU dan NL. GB belum masuk Gold.

## 8. Pemanfaatan prakiraan dan stakeholder

Ada dua prakiraan dengan jarak berbeda. Model 1 jam memprediksi beban satu jam
ke depan untuk DE. Model day-ahead memprediksi 24 jam ke depan untuk DE dan NL.
Keduanya bebas kebocoran data, tetapi masih prototipe dengan data historis.

Galat pada test set:

| Model | Negara | MAE (MW) | MAPE (%) |
| --- | --- | ---: | ---: |
| 1 jam | DE | 887,4 | 1,62 |
| 24 jam | DE | 2.270,8 | 3,95 |
| 24 jam | NL | 594,4 | 3,83 |

Stakeholder dan keputusan yang bisa diambil:

| Stakeholder | Horizon relevan | Keputusan |
| --- | --- | --- |
| Operator transmisi (TSO) | 1 jam dan 24 jam | Menyiapkan cadangan operasi, mengaktifkan pembangkit, mengelola kemacetan, dan menyeimbangkan sistem |
| Pedagang dan peserta pasar | 24 jam | Menyusun tawaran day-ahead dan menyesuaikan posisi intraday |
| Operator pembangkit dan energi terbarukan | 24 jam | Menjadwalkan dispatch, memilih jendela pemeliharaan, dan mengatur penyimpanan |
| Distributor dan pemerintah daerah | 24 jam | Merencanakan pengisian kendaraan listrik, demand response, dan kesiapan jaringan lokal |
| Regulator dan kementerian energi | 24 jam, agregat | Memantau keamanan pasokan, menilai kecukupan cadangan, dan menyusun bahan kebijakan |
| Konsumen industri dan agregator | 24 jam | Menggeser beban ke jam yang lebih murah dan mengikuti program demand response |
| Peneliti dan publik | keduanya | Menilai konsistensi sumber dan memakai data terbuka untuk analisis |

Pemerintah dan regulator tidak memakai prakiraan ini untuk keputusan
operasional. Yang realistis: memantau keamanan pasokan, menilai kecukupan
cadangan, dan memakai konsistensi data sebagai bahan kebijakan keterbukaan data.

Batas yang harus disebut saat presentasi: horizon terbatas, cakupan hanya DE dan
NL, model 1 jam khusus DE, dan ini prototipe dengan data historis. Angka di atas
menggambarkan potensi, bukan jaminan operasi.

## 9. Cara menjalankan

Prasyarat: Podman, `podman-compose`, Python 3.12, dan `uv`.

```bash
make setup              # pasang dependensi, termasuk extra dev
make test               # 168 tes
make prefect-up         # Prefect server dan worker
make prefect-deploy     # daftarkan empat deployment
make prefect-run        # jalankan satu run batch
make streaming-build    # bangun image streaming
make streaming-up       # Redpanda, topik, producer, consumer
make stream-publish     # terbitkan event stream ke Bronze, Silver, Gold
make trino-up
make dashboard-up
make api-up
make monitoring-up
make backup
```

Urutan lengkap dari clone ada di `README.md`. Isi `.env` dari `.env.example`,
lalu isi token ENTSO-E, kata sandi Postgres, kredensial Garage, kata sandi
Grafana, dan `API_JWT_SECRET`.

## 10. Pengujian

- `uv run pytest` melaporkan 168 tes lulus pada `main`.
- `make test` menjalankan perintah yang sama.
- Tes mencakup ingest, revisi sumber, Silver, katalog, lineage, metrik, alert,
  konfigurasi Prefect, streaming, API, dashboard, penerbitan stream, dan
  penggabungan Gold.
- `podman-compose -f compose.yaml config -q` memvalidasi seluruh berkas compose.
- Clone bersih branch `feat/lokal-30nov` pada commit `30edef0` lulus 161 tes,
  tercatat di `docs/evidence/2026-11-19-clone-bersih.md`. Angka itu berlaku untuk
  commit saat itu; `main` sekarang lulus 168 tes.

## 11. Bukti

Seluruh bukti ada di `docs/evidence/`.

| Berkas | Isi |
| --- | --- |
| `2026-11-09-ingest-bronze.md` | Ingest Bronze dan batch idempoten |
| `2026-11-10-garage-iceberg.md` | Garage dan katalog Iceberg |
| `2026-11-10-prefect-deployment.md` | Deployment Prefect |
| `2026-11-10-entsoe-postgres-iceberg.md` | ENTSO-E dan katalog Postgres |
| `2026-11-13-redpanda-trino.md` | Redpanda dan Trino |
| `2026-11-14-platform-f01-f17.md` | Platform, backup, restore, pembaruan 29 November |
| `2026-11-18-silver-quality-gate.md` | Quality gate Silver |
| `2026-11-18-catalog-lineage.md` | Katalog dan lineage |
| `2026-11-29-lineage-gold.png` | Tangkapan lineage Gold di Marquez |
| `2026-11-18-metrics-logging.md` | Metrik dan log |
| `2026-11-19-revisi-sumber-dan-pemicu-silver.md` | Revisi sumber dan pemicu Silver |
| `2026-11-19-clone-bersih.md` | Tes dari clone bersih, terakhir 161 tes |
| `2026-11-29-api-jwt.md` | API, JWT, peran, audit log |
| `2026-11-29-dashboard-streamlit.md` | Dashboard Streamlit dan tangkapan layar |
| `2026-11-29-restore-rto-rpo.md` | Restore destruktif, RTO dan RPO |
| `2026-11-29-streaming-event-time.md` | Dedup, watermark, DLQ, commit manual |
| `2026-11-30-stream-batch-bridge.md` | Jembatan parquet stream ke Gold |
| `2026-11-30-gold-10-queries.md` | Keluaran 10 query Gold di Trino |
| `2026-11-30-ml-and-backfill.md` | Eksperimen MLflow, prediksi, payload rusak, dan backfill idempoten |
| `2026-12-07-nl-gold-day-ahead.md` | Gold untuk DE dan NL, perbaikan dedup Bronze, dan model day-ahead 24 jam |

## 12. Keterbatasan dan risiko

- Artefak model disimpan di `EUROGRID_DATA_DIR/models` dan diunggah ke Garage S3
  pada `s3://<bucket>/models/<model_version>/`. Unggahan bersifat best effort,
  gagal unggah tidak membatalkan pelatihan. Prediksi lama per `model_version`
  belum punya kebijakan retensi.
- Jembatan stream memproses DE_LU dan NL. Tabel Bronze dan Silver stream
  bertambah secara append, dan berkas parquet kosong atau rusak dilewati.
- Gold dibangun ulang penuh setiap penerbitan stream, tanpa training atau
  inference ulang.
- API memakai akun demo bila `EUROGRID_API_USERS` kosong. Bila
  `API_JWT_SECRET` kosong, rahasia dibuat acak per proses. Rate limit belum ada,
  dan audit log belum dirotasi.
- Backup belum mencakup Redpanda, alert, Prometheus, Grafana, dan Marquez. RPO
  dengan penulisan aktif belum diuji.
- Token ENTSO-E sempat tercetak di log container sebelum diperbaiki. Token
  sebaiknya dirotasi.
- Angka baris di dokumen ini adalah snapshot data 1 sampai 22 November 2026,
  bukan hasil hitung ulang otomatis. Laporan diperbarui 7 Desember 2026,
  sedangkan sebagian dokumen bukti tanggal 29 dan 30 November memakai rentang
  tanggal yang berbeda.
- Harga NL tanggal 21 November tidak tersedia di sumber, sehingga hari itu
  kosong di Gold.
- Model 24 jam memakai fitur yang diketahui pada waktu keputusan, termasuk cuaca
  teramati. Prakiraan cuaca untuk jam target belum dipakai.
- Baru horizon 24 jam. Kurva galat t+1 sampai t+24 belum dibuat.
- Model 1 jam tetap khusus DE. NL baru punya model day-ahead.
- GB tidak dimasukkan karena ENTSO-E tidak menyediakan beban, pembangkitan, dan
  harga GB. Semua permintaan mengembalikan "No matching data", sedangkan data GB
  di stream adalah fallback simulasi, bukan data nyata.

## 13. Rencana berikutnya

| Prioritas | Pekerjaan | Pemilik | Ukuran selesai |
| --- | --- | --- | --- |
| 1 | Tambah prakiraan cuaca historis untuk model 24 jam | Jim | Model 24 jam memakai cuaca prakiraan |
| 2 | Buat kurva galat t+1 sampai t+24 | Jim | MAE dilaporkan per horizon |
| 3 | Menjadikan Metabase opsional agar hemat memori saat demo | Ian | Service Metabase punya profil terpisah |
| 4 | Mencari sumber data GB alternatif (Elexon atau NESO) | El | Sumber dan lisensi GB jelas |
| 5 | Menyiapkan narasi demo singkat untuk setiap bagian | Tim | Naskah demo siap |

## 14. Struktur repositori

```text
flows/            flow Prefect batch, Gold, dan stream-publish
src/eurogrid/     paket Python: ingest, silver, gold, streaming, api, dashboard
infra/            konfigurasi dan image Garage, Iceberg, Prefect, Trino,
                  MLflow, API, dashboard, Prometheus, Grafana
tests/            168 tes
docs/             PRD, arsitektur, kontrak data, bukti
config/           katalog dataset dan konfigurasi streaming
data/bronze/      parquet lokal
```

## 15. Tim

| Nama | Peran |
| --- | --- |
| Ian | Platform, storage, deployment, backup |
| Nad | Kualitas data, katalog, lineage, observability, tes |
| Jim | Analitik, Gold, ML |
| El | Serving, dashboard, keamanan, stream |

El dan Elias adalah orang yang sama. Dokumen sebelumnya menampilkan keduanya
sebagai dua anggota terpisah.
