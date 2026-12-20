# Baseline naif untuk model peramalan beban

Tanggal: 19 Desember 2026. Rentang data: `2026-11-01` sampai `2026-11-22`,
negara `de`, zona `DE-LU`.

## Tujuan

Laporan model menyebut MAE `candidate_hist_gradient_boosting` sebesar 887,3881 MW.
Angka itu belum punya pembanding. Dokumen ini menambahkan baseline naif pada
test set yang sama supaya nilai model bisa dinilai, bukan hanya dilaporkan.

Baseline naif yang dipakai:

- `load_lag_1h_mw`: nilai beban satu jam sebelumnya (persistence);
- `load_lag_24h_mw`: nilai beban pada jam yang sama hari sebelumnya;
- `load_lag_168h_mw`: nilai beban pada jam yang sama satu minggu sebelumnya;
- `load_rolling_mean_24h_mw`: rata-rata 24 jam sebelumnya.

## Cara mereproduksi

Fitur dibangun ulang dari Bronze lokal, melewati quality gate Silver, lalu
memakai `build_mart_forecast_features` dan `time_based_split` yang sama dengan
pipeline pelatihan:

```python
frames = collect_frames(Path("data"))
silver = {
    k: validate_frame(frames[k], r, run_id="local").passed
    for k, r in RULES.items() if k in frames
}
feat = build_mart_forecast_features(
    cut(silver["energy_charts_public_power"]),
    cut(silver["energy_charts_price"]),
    cut(silver["open_meteo_weather_hourly"]),
    cut(silver["entsoe_actual_load"]),
    country="de", bzn="DE-LU", location="berlin",
)
train, test = time_based_split(feat, test_ratio=0.2)
```

Hasil pembagian: 505 baris, 404 baris latih, 101 baris uji. Test set mencakup
`2026-11-18 19:00` sampai `2026-11-22 23:00` UTC.

## Hasil pada 101 baris uji

| Model atau baseline | MAE (MW) | RMSE (MW) | MAPE (%) | R2 |
| --- | ---: | ---: | ---: | ---: |
| `candidate_hist_gradient_boosting-383b6341-s42` | 876,9545 | 1.119,5048 | 1,6065 | 0,9808 |
| `baseline_ridge-383b6341-s42` | 1.329,5989 | 1.689,6160 | 2,4464 | 0,9564 |
| `load_lag_1h_mw` | 1.801,7871 | 2.313,4927 | 3,2605 | 0,9182 |
| `load_lag_168h_mw` | 1.631,3322 | 2.110,5439 | 3,0025 | 0,9319 |
| `load_lag_24h_mw` | 3.318,4480 | 5.026,2603 | 6,2657 | 0,6139 |
| `load_rolling_mean_24h_mw` | 6.478,1614 | 7.600,7063 | 12,1365 | 0,1170 |

## Kesimpulan

- HistGradientBoosting menurunkan MAE sekitar 51 persen dibanding persistence
  `load_lag_1h_mw` dan sekitar 46 persen dibanding `load_lag_168h_mw`.
- Ridge juga mengalahkan semua baseline naif, tetapi masih lebih buruk dari
  HistGradientBoosting.
- Baseline 24 jam sebelumnya dan rata-rata 24 jam sebelumnya jauh lebih buruk
  karena beban listrik punya pola harian yang kuat. Angka ini menunjukkan bahwa
  fitur lag dan model non-linear memang memberi nilai tambah.

## Batasan

- Dataset hasil rekonstruksi lokal punya hash `94f62761ad94` dan 404 baris
  latih. Laporan resmi memakai hash `383b634150dd` dengan 403 baris latih.
  Karena itu MAE model di sini (`876,9545`) tidak identik dengan angka resmi
  (`887,3881`). Semua model dan baseline di tabel di atas dievaluasi pada 101
  baris uji yang sama, jadi perbandingannya tetap sah.
- Baseline naif tidak memakai model atau pelatihan. Nilainya hanya nilai lag
  dari baris uji.
- Pembanding ini belum mencakup model day-ahead 24 jam. Model itu punya bukti
  terpisah di `2026-12-07-nl-gold-day-ahead.md`.