# F-10 SQL: keluaran 10 query Gold di Trino

Tanggal: 29 November 2026. Dijalankan di mesin pengembang dengan Trino 484,
katalog `iceberg`, schema `gold`.

Parameter:

- `start_date` = `2026-11-14`
- `end_date` = `2026-11-22`
- `country` = `de`
- `bzn` = `DE-LU`

SQL lengkap ada di [`sql/gold_queries.sql`](../../sql/gold_queries.sql).
Query dijalankan lewat `render_query()` yang sama dengan dashboard dan API,
jadi validasi tanggal dan identifier identik.

## Ringkasan

| No | Query | Baris |
| ---: | --- | ---: |
| 1 | `hourly_generation_mix` | 4515 |
| 2 | `hourly_renewable_share` | 215 |
| 3 | `daily_peak_load_hours` | 9 |
| 4 | `daily_price_summary` | 9 |
| 5 | `negative_price_intervals` | 0 |
| 6 | `peak_vs_offpeak_price` | 9 |
| 7 | `load_source_reconciliation` | 215 |
| 8 | `weather_load_sensitivity` | 9 |
| 9 | `load_forecast_vs_actual` | 215 |
| 10 | `gold_mart_freshness` | 4 |

## 1. hourly_generation_mix

Bauran pembangkitan per jam per jenis energi.

Jumlah baris: **4515**

Kolom: `hour_utc`, `country`, `series_id`, `series_name`, `energy_group`, `avg_mw`, `share_of_load_pct`

Tiga baris pertama:

```json
[
  {
    "hour_utc": "2026-11-14 00:00:00+00:00",
    "country": "de",
    "series_id": "biomass",
    "series_name": "Biomass",
    "energy_group": "renewable",
    "avg_mw": 3751.9,
    "share_of_load_pct": 8.011907138837964
  },
  {
    "hour_utc": "2026-11-14 00:00:00+00:00",
    "country": "de",
    "series_id": "cross_border_electricity_trading",
    "series_name": "Cross border electricity trading",
    "energy_group": "other",
    "avg_mw": -5724.2,
    "share_of_load_pct": -12.223609063177664
  },
  {
    "hour_utc": "2026-11-14 00:00:00+00:00",
    "country": "de",
    "series_id": "fossil_brown_coal_lignite",
    "series_name": "Fossil brown coal / lignite",
    "energy_group": "fossil",
    "avg_mw": 8098.3,
    "share_of_load_pct": 17.293325403782482
  }
]
```

## 2. hourly_renewable_share

Tren porsi energi terbarukan vs fosil per jam.

Jumlah baris: **215**

Kolom: `hour_utc`, `country`, `renewable_mw`, `fossil_mw`, `load_mw`, `renewable_share_of_load_pct`

Tiga baris pertama:

```json
[
  {
    "hour_utc": "2026-11-14 00:00:00+00:00",
    "country": "de",
    "renewable_mw": 29275.425,
    "fossil_mw": 20425.675000000003,
    "load_mw": 46829.05,
    "renewable_share_of_load_pct": 62.51552188225043
  },
  {
    "hour_utc": "2026-11-14 01:00:00+00:00",
    "country": "de",
    "renewable_mw": 28936.749999999996,
    "fossil_mw": 20430.125000000004,
    "load_mw": 46186.5,
    "renewable_share_of_load_pct": 62.65196540114535
  },
  {
    "hour_utc": "2026-11-14 02:00:00+00:00",
    "country": "de",
    "renewable_mw": 28584.924999999996,
    "fossil_mw": 20736.2,
    "load_mw": 46141.35,
    "renewable_share_of_load_pct": 61.95077733963137
  }
]
```

## 3. daily_peak_load_hours

Beban puncak harian dan jam kejadiannya.

Jumlah baris: **9**

Kolom: `event_date`, `country`, `peak_hour_utc`, `peak_load_mw`

Tiga baris pertama:

```json
[
  {
    "event_date": "2026-11-14",
    "country": "de",
    "peak_hour_utc": "2026-11-14 11:00:00+00:00",
    "peak_load_mw": 58539.25
  },
  {
    "event_date": "2026-11-15",
    "country": "de",
    "peak_hour_utc": "2026-11-15 10:00:00+00:00",
    "peak_load_mw": 55727.4
  },
  {
    "event_date": "2026-11-16",
    "country": "de",
    "peak_hour_utc": "2026-11-16 10:00:00+00:00",
    "peak_load_mw": 67864.8
  }
]
```

## 4. daily_price_summary

Ringkasan harga day-ahead harian DE-LU.

Jumlah baris: **9**

Kolom: `event_date`, `bzn`, `avg_price_eur_mwh`, `min_price_eur_mwh`, `max_price_eur_mwh`, `stddev_price_eur_mwh`, `interval_count`, `completeness_pct`

Tiga baris pertama:

```json
[
  {
    "event_date": "2026-11-14",
    "bzn": "DE-LU",
    "avg_price_eur_mwh": 196.691875,
    "min_price_eur_mwh": 144.93,
    "max_price_eur_mwh": 267.45,
    "stddev_price_eur_mwh": 32.95371780721727,
    "interval_count": 96,
    "completeness_pct": 100.0
  },
  {
    "event_date": "2026-11-15",
    "bzn": "DE-LU",
    "avg_price_eur_mwh": 138.40114583333335,
    "min_price_eur_mwh": 97.85,
    "max_price_eur_mwh": 179.75,
    "stddev_price_eur_mwh": 24.368691656756337,
    "interval_count": 96,
    "completeness_pct": 100.0
  },
  {
    "event_date": "2026-11-16",
    "bzn": "DE-LU",
    "avg_price_eur_mwh": 197.52354166666672,
    "min_price_eur_mwh": 111.53,
    "max_price_eur_mwh": 273.0,
    "stddev_price_eur_mwh": 45.606841545868214,
    "interval_count": 96,
    "completeness_pct": 100.0
  }
]
```

## 5. negative_price_intervals

Hari dengan interval harga negatif.

Jumlah baris: **0**

Kolom: `event_date`, `bzn`, `negative_interval_count`, `min_price_eur_mwh`, `avg_price_eur_mwh`

Tiga baris pertama:

```json
[]
```

## 6. peak_vs_offpeak_price

Perbandingan harga jam puncak vs luar jam puncak.

Jumlah baris: **9**

Kolom: `event_date`, `bzn`, `peak_avg_price_eur_mwh`, `offpeak_avg_price_eur_mwh`, `peak_spread_eur_mwh`

Tiga baris pertama:

```json
[
  {
    "event_date": "2026-11-14",
    "bzn": "DE-LU",
    "peak_avg_price_eur_mwh": 202.27854166666668,
    "offpeak_avg_price_eur_mwh": 191.1052083333333,
    "peak_spread_eur_mwh": 11.173333333333375
  },
  {
    "event_date": "2026-11-15",
    "bzn": "DE-LU",
    "peak_avg_price_eur_mwh": 137.573125,
    "offpeak_avg_price_eur_mwh": 139.22916666666666,
    "peak_spread_eur_mwh": -1.6560416666666526
  },
  {
    "event_date": "2026-11-16",
    "bzn": "DE-LU",
    "peak_avg_price_eur_mwh": 222.796875,
    "offpeak_avg_price_eur_mwh": 172.25020833333335,
    "peak_spread_eur_mwh": 50.54666666666665
  }
]
```

## 7. load_source_reconciliation

Rekonsiliasi beban Energy-Charts vs ENTSO-E.

Jumlah baris: **215**

Kolom: `timestamp_utc`, `country`, `bzn`, `energy_charts_load_mw`, `entsoe_load_mw`, `diff_mw`, `abs_diff_pct`

Tiga baris pertama:

```json
[
  {
    "timestamp_utc": "2026-11-14 00:00:00+00:00",
    "country": "de",
    "bzn": "DE-LU",
    "energy_charts_load_mw": 46829.05,
    "entsoe_load_mw": 47356.850034999996,
    "diff_mw": -527.8000349999929,
    "abs_diff_pct": 1.1145167691894882
  },
  {
    "timestamp_utc": "2026-11-14 01:00:00+00:00",
    "country": "de",
    "bzn": "DE-LU",
    "energy_charts_load_mw": 46186.5,
    "entsoe_load_mw": 46697.321014999994,
    "diff_mw": -510.8210149999941,
    "abs_diff_pct": 1.0938979022713304
  },
  {
    "timestamp_utc": "2026-11-14 02:00:00+00:00",
    "country": "de",
    "bzn": "DE-LU",
    "energy_charts_load_mw": 46141.34999999999,
    "entsoe_load_mw": 46645.278785,
    "diff_mw": -503.928785000011,
    "abs_diff_pct": 1.0803425301041665
  }
]
```

## 8. weather_load_sensitivity

Sensitivitas beban dan harga terhadap suhu serta radiasi.

Jumlah baris: **9**

Kolom: `event_date`, `country`, `avg_temp_c`, `avg_wind_kmh`, `avg_radiation_wm2`, `avg_load_mw`, `avg_price_eur_mwh`

Tiga baris pertama:

```json
[
  {
    "event_date": "2026-11-14",
    "country": "de",
    "avg_temp_c": 4.041666666666666,
    "avg_wind_kmh": 10.166666666666666,
    "avg_radiation_wm2": 64.16666666666667,
    "avg_load_mw": 52355.52083333334,
    "avg_price_eur_mwh": 196.69187499999998
  },
  {
    "event_date": "2026-11-15",
    "country": "de",
    "avg_temp_c": 4.016666666666667,
    "avg_wind_kmh": 13.512500000000001,
    "avg_radiation_wm2": 58.166666666666664,
    "avg_load_mw": 49607.25520833332,
    "avg_price_eur_mwh": 138.40114583333335
  },
  {
    "event_date": "2026-11-16",
    "country": "de",
    "avg_temp_c": 7.825,
    "avg_wind_kmh": 17.520833333333336,
    "avg_radiation_wm2": 33.875,
    "avg_load_mw": 59318.94583333334,
    "avg_price_eur_mwh": 197.52354166666666
  }
]
```

## 9. load_forecast_vs_actual

Perbandingan prediksi model ML vs beban aktual.

Sejak 7 Desember 2026, query ini hanya memakai versi model dengan
`predicted_at` terbaru, supaya galat dan grafik tidak mencampur dua versi.
Keluaran di bawah adalah hasil eksekusi 30 November 2026, sebelum perubahan itu,
ketika tabel masih memuat dua versi model.

Jumlah baris: **215**

Kolom: `timestamp_utc`, `country`, `model_version`, `predicted_load_mw`, `actual_load_mw`, `abs_error_mw`, `error_status`, `predicted_at`

Tiga baris pertama:

```json
[
  {
    "timestamp_utc": "2026-11-14 00:00:00+00:00",
    "country": "de",
    "model_version": "candidate_hist_gradient_boosting-1db43b2f-s42",
    "predicted_load_mw": 46617.689614776034,
    "actual_load_mw": 46829.05,
    "abs_error_mw": 211.36038522396848,
    "error_status": "OK",
    "predicted_at": "2026-11-29 14:17:11.740357+00:00"
  },
  {
    "timestamp_utc": "2026-11-14 01:00:00+00:00",
    "country": "de",
    "model_version": "candidate_hist_gradient_boosting-1db43b2f-s42",
    "predicted_load_mw": 45962.58209779725,
    "actual_load_mw": 46186.5,
    "abs_error_mw": 223.91790220275288,
    "error_status": "OK",
    "predicted_at": "2026-11-29 14:17:11.740357+00:00"
  },
  {
    "timestamp_utc": "2026-11-14 02:00:00+00:00",
    "country": "de",
    "model_version": "candidate_hist_gradient_boosting-1db43b2f-s42",
    "predicted_load_mw": 46028.8960342818,
    "actual_load_mw": 46141.34999999999,
    "abs_error_mw": 112.45396571818856,
    "error_status": "OK",
    "predicted_at": "2026-11-29 14:17:11.740357+00:00"
  }
]
```

## 10. gold_mart_freshness

Indikator freshness dan jumlah baris seluruh tabel Gold.

Jumlah baris: **4**

Kolom: `table_name`, `row_count`, `last_updated_at`

Tiga baris pertama:

```json
[
  {
    "table_name": "mart_hourly_mix",
    "row_count": 10584,
    "last_updated_at": "2026-11-29 14:17:05.441331+00:00"
  },
  {
    "table_name": "mart_forecast_features",
    "row_count": 504,
    "last_updated_at": "2026-11-29 14:17:05.626914+00:00"
  },
  {
    "table_name": "mart_daily_price",
    "row_count": 22,
    "last_updated_at": "2026-11-29 14:17:05.502387+00:00"
  }
]
```

## Catatan

- `negative_price_intervals` mengembalikan 0 baris karena tidak ada interval
  harga negatif pada rentang ini. Query tetap berhasil dijalankan.
- `hourly_generation_mix` mengembalikan 4.515 baris karena satu baris per jam
  per `series_id`.
- `load_source_reconciliation` terisi dari data stream yang sudah dikonsolidasi
  ke Gold, bukan hanya data batch.
- Angka ini snapshot 14 sampai 22 November 2026. Rentang lain dapat berbeda.
