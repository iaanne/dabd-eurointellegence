# F-03, F-11, F-12: backfill idempoten, eksperimen MLflow, dan prediksi

Tanggal: 30 November 2026. Dijalankan di mesin pengembang dengan Trino, Iceberg,
MLflow, dan data Gold yang sudah berisi stream.

## F-11: dua eksperimen pada test set yang sama

Experiment MLflow: `eurogrid-load-forecast` (`experiment_id=1`). Dua run terbaru
memakai dataset versi `4d8a993d24f4`, kode `62fd74a`, split waktu 80/20, dan seed
42.

| Model | Run ID | MAE | RMSE | MAPE | R2 |
| --- | --- | ---: | ---: | ---: | ---: |
| `baseline_ridge` | `58a17ce7f6c849618720f290fc7bf729` | 1.302,3521 | 1.642,627 | 2,3792% | 0,9588 |
| `candidate_hist_gradient_boosting` | `3126149045164591a20b7f533757a063` | 887,3881 | 1.133,3835 | 1,6188% | 0,9804 |

Parameter:

```text
baseline_ridge: model_type=Ridge, alpha=1.0, seed=42, test_ratio=0.2
candidate_hist_gradient_boosting: model_type=HistGradientBoostingRegressor,
  max_iter=200, learning_rate=0.05, max_depth=6, seed=42, test_ratio=0.2
```

Artefak tersimpan di `data/models/`:

```text
baseline_ridge-4d8a993d-s42/model.pkl                 1,9 KB
baseline_ridge-4d8a993d-s42/metadata.json             708 B
candidate_hist_gradient_boosting-4d8a993d-s42/model.pkl    322 KB
candidate_hist_gradient_boosting-4d8a993d-s42/metadata.json 818 B
latest_report.json                                    1,5 KB
```

Model terbaik: `candidate_hist_gradient_boosting-4d8a993d-s42`, MAE 887,3881.
Baris latih 403, baris uji 101.

Perbaikan yang dilakukan: flow Gold sekarang menyimpan artefak ke
`EUROGRID_DATA_DIR/models`, bukan path relatif `/app/data/models` yang hilang
saat container dibuat ulang.

## F-12: prediksi dan payload rusak

Batch inference memakai model terbaik dan menulis
`gold.ml_load_predictions`:

```text
model_version : candidate_hist_gradient_boosting-4d8a993d-s42
rows_total    : 1.008  (dua versi model, masing-masing 504 input)
rows_ok       : 480
rows_malformed: 24
```

Setiap baris membawa `input_record_id`, `model_version`, `predicted_at`, nilai
prediksi, nilai aktual, dan `error_status`. Contoh payload rusak:

```text
input_record_id    : 18d1e2c927a84676
model_version      : candidate_hist_gradient_boosting-4d8a993d-s42
error_status       : MALFORMED_INPUT:load_lag_24h_mw_kosong
predicted_load_mw  : kosong
actual_load_mw     : 64930,825
```

Baris dengan fitur tidak lengkap ditandai, bukan dipaksa diprediksi. Tabel
menyimpan 1.008 baris karena prediksi versi model lama tidak dihapus.

## F-03: backfill idempoten

Rentang uji 2026-11-14 sampai 2026-11-16, dijalankan dua kali:

```text
run 1: 5 detik
run 2: 4 detik
```

Hasil `publish-gold` pada run kedua:

```json
{
  "table": "gold.mart_hourly_mix",
  "rows": 10584,
  "created": false
}
```

Perbandingan Trino sebelum dan sesudah dua run:

| Tabel | Baris | Jumlah nilai | Sama |
| --- | ---: | ---: | --- |
| `mart_hourly_mix` | 10.584 | 75.133.710,05 | Ya |
| `mart_daily_price` | 22 | 5.133,088 | Ya |
| `mart_forecast_features` | 504 | 29.406.530,25 | Ya |

Tidak ada baris di luar rentang yang hilang dan tidak ada duplikasi di dalam
rentang. `merge_incremental` mengganti hanya jendela tanggal yang diminta.

## Uji otomatis

```text
uv run pytest
161 passed
```

Tes terkait sudah ada di `tests/test_ml_pipeline.py`, termasuk
`test_batch_inference_tandai_payload_rusak`, dan di `tests/test_gold_marts.py`
termasuk `test_backfill_idempoten_dua_kali_sama`.

## Batasan

- Metrik berbeda dari run 22 November karena dataset versi berubah setelah data
  stream masuk Gold.
- Prediksi lama tetap tersimpan per `model_version`; belum ada kebijakan retensi.
- Artefak disimpan di host `data/models`, bukan di object storage MLflow.
  Backend MLflow hanya menyimpan metrik, parameter, dan tag.
