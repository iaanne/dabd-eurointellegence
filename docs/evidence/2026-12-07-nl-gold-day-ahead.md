# Gold untuk DE dan NL, serta model day-ahead 24 jam

Tanggal: 7 Desember 2026. Rentang data: `2026-11-01` sampai `2026-11-22`.

Dokumen ini mencatat dua perubahan. Pertama, Gold kini memuat dua negara, yaitu
`de` dengan zona `DE-LU` dan `nl` dengan zona `NL`. Kedua, ada model prakiraan
24 jam terpisah dari model 1 jam yang sudah ada.

## 1. Menarik data NL

Perintah yang dijalankan:

```bash
eurogrid ingest-energy-charts --dataset public_power --country nl \
  --start 2026-11-01 --end 2026-11-22
eurogrid ingest-energy-charts --dataset price --country nl --bzn NL \
  --start 2026-11-01 --end 2026-11-20
eurogrid ingest-energy-charts --dataset price --country nl --bzn NL \
  --start 2026-11-22 --end 2026-11-22
eurogrid ingest-weather --location amsterdam --country nl \
  --latitude 52.37 --longitude 4.90 --start 2026-11-01 --end 2026-11-22
eurogrid ingest-entsoe --country nl --bzn 10YNL----------L \
  --start 2026-11-01 --end 2026-11-22
```

Hasil ingest:

| Dataset | Baris | Catatan |
| --- | ---: | --- |
| `public_power` NL | 29.568 | 14 seri, termasuk `Load` |
| `price` NL | 2.016 | 21 hari, tanggal 21 November kosong di sumber |
| Cuaca Amsterdam | 2.112 | 22 hari, 4 variabel |
| Beban ENTSO-E NL | 2.112 | 22 hari, interval 15 menit |

Harga NL untuk 21 November tidak tersedia. API Energy-Charts mengembalikan
HTTP 404 untuk tanggal itu, jadi hari tersebut dilewati, bukan dipaksa diisi.

## 2. Perbaikan kunci deduplikasi Bronze

Sebelumnya `_normalize` di `src/eurogrid/bronze/warehouse.py` memakai kunci
`(series_id, timestamp_utc)` tanpa negara. Akibatnya baris DE dan NL pada jam
yang sama saling menimpa. Kunci sekarang menyertakan `country`, `bidding_zone`,
dan `location` bila ada. Setelah perbaikan, DE dan NL hidup berdampingan.

## 3. Isi Gold

Snapshot setelah `publish-gold --start 2026-11-01 --end 2026-11-22`:

| Tabel | Baris | DE | NL |
| --- | ---: | ---: | ---: |
| `mart_hourly_mix` | 17.983 | 10.605 | 7.378 |
| `mart_daily_price` | 44 | 22 | 22 |
| `mart_forecast_features` | 1.032 | 505 | 527 |
| `mart_forecast_features_24h` | 1.008 | 505 | 503 |
| `ml_load_predictions` | 1.008 | 1.008 | 0 |
| `ml_load_predictions_day_ahead` | 1.008 | 505 | 503 |

Harga NL dimasukkan setelah pengecekan ulang lisensi. Respons Energy-Charts
untuk zona NL mencantumkan lisensi CC BY 4.0, dan lisensi asli tetap disimpan
di kolom `license` pada setiap baris. Aturan PRD nomor 2 memang meminta
pengecekan ulang sebelum harga di luar DE-LU dipakai.

## 4. Model day-ahead 24 jam

Mart `mart_forecast_features_24h` dibentuk dari fitur pada waktu keputusan `t`
dengan target digeser 24 jam ke depan, dipisah per negara. Model dilatih per
negara agar dua negara tidak tercampur.

Perintah:

```bash
eurogrid train-day-ahead
eurogrid predict-day-ahead
```

Hasil pada test set:

| Negara | Model terpilih | MAE (MW) | RMSE (MW) | MAPE (%) | R2 |
| --- | --- | ---: | ---: | ---: | ---: |
| DE | `candidate_hist_gradient_boosting-466cf6c3-s42` | 2.270,78 | 2.709,93 | 3,945 | 0,8928 |
| NL | `baseline_ridge-1e97eb05-s42` | 594,42 | 800,37 | 3,829 | 0,5374 |

Untuk NL, baseline Ridge mengalahkan HistGradientBoosting (688,08 MW), jadi
yang dipakai adalah baseline.

Galat pada dashboard untuk 16 sampai 22 November:

- DE: 1.518,7 MW.
- NL: 655,4 MW.

## 5. Cara menampilkan

Dashboard kini punya pemilih negara Jerman dan Belanda. Zona harga mengikuti
negara yang dipilih. Bagian "Prediksi day-ahead 24 jam" menampilkan prediksi
24 jam beserta rata-rata galatnya.

## 6. Batasan

- Model 24 jam memakai fitur yang diketahui pada waktu keputusan `t`, termasuk
  cuaca teramati pada `t`. Ini bebas kebocoran, tetapi belum memakai prakiraan
  cuaca untuk jam target `t+24`. Prakiraan cuaca historis dari Open-Meteo
  Historical Forecast API masih rencana lanjutan.
- Baru horizon 24 jam. Kurva galat untuk t+1 sampai t+24 belum dibuat.
- Model 1 jam tetap khusus DE. NL baru punya model day-ahead.
- Harga NL 21 November tidak ada di sumber.
- GB tidak dimasukkan. ENTSO-E mengembalikan "No matching data" untuk beban,
  pembangkitan, dan harga GB. Data GB yang ada di parquet stream adalah fallback
  simulasi (metadata `simulated=true`), bukan data nyata, sehingga tidak layak
  masuk Gold.
