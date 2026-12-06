# F-13: dashboard analitik Gold dengan Streamlit

Tanggal: 29 November 2026. Dijalankan di mesin pengembang dengan Podman Compose
proyek `eurogrid`, katalog Iceberg di Garage, dan Trino 484.

## Yang dibangun

| Bagian | Berkas | Isi |
| --- | --- | --- |
| Logika filter dan SQL | `src/eurogrid/dashboard/queries.py` | Validasi rentang tanggal, tiga dimensi filter, query untuk lima kartu, dan fungsi KPI murni |
| Antarmuka | `src/eurogrid/dashboard/app.py` | Sidebar filter, empat metrik, empat grafik Plotly, tabel freshness, refresh 60 detik |
| Image | `infra/dashboard/Dockerfile` | Image Streamlit dengan paket `.[dashboard]` |
| Compose | `compose.yaml` | Service `dashboard`, port `127.0.0.1:8501`, host Trino `trino` |
| Perintah | `Makefile` | `dashboard-build`, `dashboard-up`, `dashboard-local` |
| Tes | `tests/test_dashboard_queries.py` | Sembilan tes untuk filter, SQL, dan KPI |
| ADR | `docs/architecture.md` | ADR-06: Streamlit menggantikan Metabase untuk F-13 |

Paparan dashboard:

![Dashboard Streamlit](images/2026-11-29-dashboard-streamlit.png)

Tabel freshness di bagian bawah halaman:

![Freshness tabel Gold](images/2026-11-29-dashboard-freshness.png)

Dashboard yang sama berjalan dari image container, diuji pada port 8512 karena
port 8501 di mesin ini dipakai proyek lain:

![Dashboard dari container](images/2026-11-29-dashboard-container.png)

## Cara menjalankan

```bash
podman-compose -p eurogrid up -d garage postgres iceberg-rest trino
uv run --extra iceberg eurogrid publish-gold
make dashboard-up        # container, http://127.0.0.1:8501
make dashboard-local     # host, Trino di localhost:8081
```

## Angka dashboard dibandingkan SQL langsung

Rentang 2026-11-16 sampai 2026-11-22, negara `de`, zona `DE-LU`. Angka
dashboard diambil dari `st.metric`, angka SQL dari Trino CLI dengan agregasi yang
sama.

| Metrik | Dashboard | SQL | Cocok |
| --- | --- | --- | --- |
| Harga rata-rata | `198.1 EUR/MWh` | 198,0692 | Ya |
| Beban puncak | `71,562.7 MW` | 71.562,7 | Ya |
| Porsi terbarukan | `63.2 %` | 63,2125 | Ya |
| Galat prediksi | `689.3 MW` | 689,2875 | Ya |

Rentang 2026-11-01 sampai 2026-11-07, filter diubah lewat widget tanggal:

| Metrik | Dashboard | SQL | Cocok |
| --- | --- | --- | --- |
| Harga rata-rata | `256.7 EUR/MWh` | 256,6998 | Ya |
| Beban puncak | `68,879.9 MW` | 68.879,875 | Ya |
| Porsi terbarukan | `41.2 %` | 41,2426 | Ya |
| Galat prediksi | `305.1 MW` | 305,1367 | Ya |

SQL pembanding:

```sql
SELECT
  (SELECT AVG(avg_price_eur_mwh)
     FROM iceberg.gold.mart_daily_price
    WHERE bzn = 'DE-LU'
      AND event_date BETWEEN DATE '2026-11-16' AND DATE '2026-11-22') AS avg_price,
  (SELECT MAX(avg_mw)
     FROM iceberg.gold.mart_hourly_mix
    WHERE country = 'de'
      AND series_id = 'load'
      AND event_date BETWEEN DATE '2026-11-16' AND DATE '2026-11-22') AS peak_load,
  (SELECT AVG(CASE WHEN load_mw > 0 THEN renewable_mw / load_mw * 100.0 END)
     FROM (SELECT hour_utc,
                  SUM(CASE WHEN energy_group = 'renewable' THEN avg_mw ELSE 0 END) AS renewable_mw,
                  MAX(CASE WHEN series_id = 'load' THEN avg_mw END) AS load_mw
             FROM iceberg.gold.mart_hourly_mix
            WHERE country = 'de'
              AND event_date BETWEEN DATE '2026-11-16' AND DATE '2026-11-22'
            GROUP BY hour_utc)) AS renewable_share,
  (SELECT AVG(ABS(predicted_load_mw - actual_load_mw))
     FROM iceberg.gold.ml_load_predictions
    WHERE country = 'de'
      AND DATE(timestamp_utc) BETWEEN DATE '2026-11-16' AND DATE '2026-11-22') AS forecast_error
```

## Freshness

Isi tabel freshness sama dengan hitungan langsung di Trino:

| Tabel | Baris | `last_updated_at` |
| --- | --- | --- |
| `mart_hourly_mix` | 10.584 | 2026-11-23 04:01:28 UTC |
| `mart_daily_price` | 22 | 2026-11-23 04:01:28 UTC |
| `mart_forecast_features` | 504 | 2026-11-23 04:01:28 UTC |
| `ml_load_predictions` | 504 | 2026-11-23 04:01:31 UTC |

## Refresh otomatis

Halaman dibuka, caption waktu tarik dicatat, lalu dibaca lagi setelah 65 detik
tanpa memuat ulang halaman:

```text
pertama: Rentang 2026-11-16 sampai 2026-11-22 · negara de · zona DE-LU · data ditarik 11:56:41 UTC
kedua  : Rentang 2026-11-16 sampai 2026-11-22 · negara de · zona DE-LU · data ditarik 11:57:41 UTC
```

Waktu berubah tepat satu menit, jadi fragmen dashboard berjalan ulang sendiri.

## Uji otomatis

```text
uv run pytest
113 passed in 8.99s
```

Sembilan tes dashboard mencakup rentang bawaan tujuh hari, rentang mengikuti
tanggal data terakhir, penolakan tanggal terbalik, penolakan identifier
berbahaya, kelengkapan query tiap kartu, dan perhitungan empat KPI termasuk
keadaan kosong.

## Batasan

- Dashboard hanya membaca tabel Gold. Kalau Gold kosong, halaman menampilkan
  peringatan dan mengarahkan ke `make publish-gold`.
- Data Gold saat ini hanya berisi negara `de` dan zona `DE-LU`. Pemilih negara
  dan zona harga hanya menawarkan Jerman dan DE-LU, supaya tidak ada pilihan
  yang menghasilkan halaman kosong. Penambahan `nl` dan `gb` menunggu Silver
  dan Gold memuat negara tersebut.
- Kartu galat prediksi dan grafik prediksi memakai satu versi model saja, yaitu
  versi dengan `predicted_at` terbaru, supaya dua versi tidak tercampur.
- Tidak ada autentikasi. Port hanya terikat ke `127.0.0.1` dan tidak dibuka ke
  jaringan.
- Metabase masih ada di stack, tetapi tidak dipakai untuk F-13. Keputusan dan
  alasannya ada di ADR-06 `docs/architecture.md`.

## Pembaruan 7 Desember 2026

Sejak catatan 29 November, dashboard menambah satu ringkasan selisih di atas
grafik rekonsiliasi. Angkanya dihitung dari kolom `diff_mw` dan `abs_diff_pct`
pada query `load_source_reconciliation`. Data di bawah diambil ulang dari stack
yang dinyalakan 7 Desember 2026, rentang `2026-11-16` sampai `2026-11-22`,
negara `de`, zona `DE-LU`.

Empat KPI pada rentang itu:

| Metrik | Nilai dashboard | SQL Trino | Cocok |
| --- | --- | --- | --- |
| Harga rata-rata | `198.1 EUR/MWh` | 198,0692 | Ya |
| Beban puncak | `71,562.7 MW` | 71.562,7 | Ya |
| Porsi terbarukan | `63.2 %` | 63,2125 | Ya |
| Galat prediksi | `670.3 MW` | 670,2854 | Ya |

Galat prediksi memakai satu versi model saja, yaitu
`candidate_hist_gradient_boosting-4d8a993d-s42`, sesuai query
`load_forecast_vs_actual`.

Ringkasan rekonsiliasi yang baru:

```text
Rata-rata selisih Energy-Charts terhadap ENTSO-E: 736.9 MW (1.26 persen) pada 167 jam irisan.
```

Untuk seluruh rentang `2026-11-01` sampai `2026-11-22`, rata-rata selisih
`695,1 MW` (`1,20 persen`) pada 479 jam. Selisih terbesar pada rentang bawaan
mencapai `7.571,5 MW` pada satu jam, sehingga rata-ratanya terangkat. Jam itu
perlu diperiksa terpisah bila angkanya dipertanyakan.

Uji otomatis: 168 lulus, termasuk 12 tes dashboard.
