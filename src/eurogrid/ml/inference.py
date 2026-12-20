"""Scheduled batch inference dan pencatatan tabel prediksi ``gold.ml_load_predictions`` (F-12)."""

from __future__ import annotations

import hashlib
import json
import pickle
import shutil
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
import pandas as pd

from ..bronze.warehouse import build_catalog
from ..config import Settings, load_settings
from ..gold.marts import GOLD_MART_KEYS, merge_incremental
from ..gold.warehouse import gold_namespace, write_gold_table
from ..lineage import emit_job
from .experiment import (
    FEATURE_COLUMNS,
    TARGET_COLUMN,
    _sha256_file,
    garage_s3_filesystem,
)

PREDICTION_COLUMNS: tuple[str, ...] = (
    "input_record_id",
    "timestamp_utc",
    "country",
    "bzn",
    "model_version",
    "predicted_at",
    "predicted_load_mw",
    "actual_load_mw",
    "error_status",
)

CORE_INFERENCE_FEATURES: tuple[str, ...] = (
    "temperature_2m_c",
    "wind_speed_10m_kmh",
    "load_lag_1h_mw",
    "load_lag_24h_mw",
)


def _record_id(country: Any, bzn: Any, ts: Any) -> str:
    raw = f"{country}|{bzn}|{ts}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def run_batch_inference(
    features_df: pd.DataFrame,
    *,
    model: Any,
    model_version: str,
    predicted_at: datetime | pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Jalankan inference batch; baris rusak/tidak lengkap ditandai ``MALFORMED_INPUT``."""
    if features_df.empty:
        return pd.DataFrame(columns=list(PREDICTION_COLUMNS))

    pred_ts = pd.Timestamp(predicted_at or datetime.now(timezone.utc))
    if pred_ts.tzinfo is None:
        pred_ts = pred_ts.tz_localize("UTC")
    else:
        pred_ts = pred_ts.tz_convert("UTC")

    work = features_df.copy()
    parsed_ts = pd.to_datetime(work.get("timestamp_utc"), utc=True, errors="coerce")

    rows: list[dict[str, Any]] = []
    valid_indices: list[int] = []
    valid_matrix_rows: list[dict[str, float]] = []

    for idx, row in work.iterrows():
        ts_val = parsed_ts.loc[idx]
        country = row.get("country")
        bzn = row.get("bzn")
        reasons: list[str] = []

        if pd.isna(ts_val):
            reasons.append("timestamp_invalid")
        if pd.isna(country) or not str(country).strip():
            reasons.append("country_kosong")
        if pd.isna(bzn) or not str(bzn).strip():
            reasons.append("bzn_kosong")

        feature_vals: dict[str, float] = {}
        for col in FEATURE_COLUMNS:
            raw_val = row.get(col)
            try:
                num = float(raw_val) if pd.notna(raw_val) else np.nan
            except (TypeError, ValueError):
                num = np.nan
                if col in CORE_INFERENCE_FEATURES:
                    reasons.append(f"{col}_bukan_angka")
            if not np.isnan(num) and not np.isfinite(num):
                reasons.append(f"{col}_tak_berhingga")
                num = np.nan
            if col in CORE_INFERENCE_FEATURES and np.isnan(num):
                reasons.append(f"{col}_kosong")
            feature_vals[col] = num

        actual_raw = row.get(TARGET_COLUMN)
        try:
            actual_val = float(actual_raw) if pd.notna(actual_raw) else np.nan
        except (TypeError, ValueError):
            actual_val = np.nan

        rec_id = _record_id(country, bzn, ts_val.isoformat() if pd.notna(ts_val) else f"row-{idx}")

        if reasons:
            rows.append(
                {
                    "input_record_id": rec_id,
                    "timestamp_utc": ts_val,
                    "country": str(country) if pd.notna(country) else "",
                    "bzn": str(bzn) if pd.notna(bzn) else "",
                    "model_version": model_version,
                    "predicted_at": pred_ts,
                    "predicted_load_mw": np.nan,
                    "actual_load_mw": actual_val,
                    "error_status": "MALFORMED_INPUT:" + ",".join(sorted(set(reasons))),
                }
            )
        else:
            valid_indices.append(len(rows))
            valid_matrix_rows.append(feature_vals)
            rows.append(
                {
                    "input_record_id": rec_id,
                    "timestamp_utc": ts_val,
                    "country": str(country),
                    "bzn": str(bzn),
                    "model_version": model_version,
                    "predicted_at": pred_ts,
                    "predicted_load_mw": np.nan,
                    "actual_load_mw": actual_val,
                    "error_status": "OK",
                }
            )

    if valid_matrix_rows:
        x_pred = pd.DataFrame(valid_matrix_rows, columns=list(FEATURE_COLUMNS))
        preds = model.predict(x_pred)
        for pos, pred_val in zip(valid_indices, preds):
            rows[pos]["predicted_load_mw"] = float(pred_val)

    result = pd.DataFrame(rows, columns=list(PREDICTION_COLUMNS))
    result["timestamp_utc"] = pd.to_datetime(result["timestamp_utc"], utc=True)
    result["predicted_at"] = pd.to_datetime(result["predicted_at"], utc=True)
    return result


def prepare_day_ahead_inputs(
    features_df: pd.DataFrame,
    *,
    target_date: str | date,
    country: str,
) -> pd.DataFrame:
    """Ambil fitur satu hari keputusan untuk meramal hari target, tanpa target aktual."""
    target_day = (
        date.fromisoformat(target_date) if isinstance(target_date, str) else target_date
    )
    decision_day = target_day - timedelta(days=1)
    if "timestamp_utc" not in features_df or "country" not in features_df:
        raise ValueError("Tabel fitur harus memiliki kolom timestamp_utc dan country.")

    timestamps = pd.to_datetime(features_df["timestamp_utc"], utc=True, errors="coerce")
    utc_dates = timestamps.dt.date
    countries = features_df["country"].astype("string").str.lower()
    selected = features_df.loc[
        (utc_dates == decision_day) & (countries == country.lower())
    ].copy()
    selected["timestamp_utc"] = timestamps.loc[selected.index]
    selected = selected.sort_values("timestamp_utc", ignore_index=True)

    decision_start = pd.Timestamp(datetime.combine(decision_day, time.min), tz="UTC")
    expected = pd.date_range(decision_start, periods=24, freq="h")
    actual = pd.DatetimeIndex(selected["timestamp_utc"])
    if not actual.equals(expected):
        raise ValueError(
            f"Fitur untuk {country.upper()} pada {decision_day} harus memiliki "
            f"24 jam berurutan; ditemukan {len(actual)} baris."
        )

    selected[TARGET_COLUMN] = np.nan
    return selected


def shift_predictions_to_target(
    predictions: pd.DataFrame, horizon_h: int
) -> pd.DataFrame:
    if horizon_h <= 0 or predictions.empty:
        return predictions
    result = predictions.copy()
    result["timestamp_utc"] = result["timestamp_utc"] + pd.Timedelta(hours=horizon_h)
    result["input_record_id"] = [
        _record_id(country, bzn, timestamp.isoformat())
        for country, bzn, timestamp in result[
            ["country", "bzn", "timestamp_utc"]
        ].itertuples(index=False, name=None)
    ]
    result["horizon_h"] = horizon_h
    return result


def load_latest_model(artifact_dir: str | Path = "data/models") -> tuple[Any, str]:
    """Muat model terbaik terbaru dan verifikasi checksum SHA-256 sebelum pickle.load.

    Catatan risiko: koneksi Garage S3 memakai HTTP pada jaringan lokal dan
    deserialisasi memakai ``pickle`` hanya untuk artefak terpercaya yang lolos
    verifikasi checksum ``model_sha256`` di ``metadata.json``.
    """
    report_path = Path(artifact_dir) / "latest_report.json"
    if not report_path.is_file():
        raise FileNotFoundError(
            f"Laporan model tidak ditemukan di {report_path}. Jalankan `eurogrid train-ml` dulu."
        )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    best_version = report["best_model_version"]
    model_dir = Path(artifact_dir) / best_version
    model_path = model_dir / "model.pkl"
    meta_path = model_dir / "metadata.json"

    if not model_path.is_file():
        fs, cfg = garage_s3_filesystem()
        if fs is not None:
            model_dir.mkdir(parents=True, exist_ok=True)
            prefix = f"{cfg.garage_bucket_warehouse}/models/{best_version}"
            for fname, target in (("model.pkl", model_path), ("metadata.json", meta_path)):
                try:
                    with fs.open_input_stream(f"{prefix}/{fname}") as f_src, target.open("wb") as f_dst:
                        shutil.copyfileobj(f_src, f_dst)
                except Exception as exc:  # noqa: BLE001
                    if fname == "model.pkl":
                        raise RuntimeError(
                            f"Gagal mengunduh artefak model dari Garage S3: {exc}"
                        ) from exc

    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        expected_sha = meta.get("model_sha256")
        if expected_sha:
            actual_sha = _sha256_file(model_path)
            if actual_sha != expected_sha:
                raise ValueError(
                    f"Checksum model {best_version} tidak cocok "
                    f"(diharapkan {expected_sha}, didapat {actual_sha})."
                )
        else:
            print(
                f"Peringatan: metadata {best_version} tidak memuat model_sha256. "
                "Verifikasi checksum dilewati, latih ulang model untuk mengaktifkannya."
            )
    else:
        print(
            f"Peringatan: metadata {best_version} tidak ditemukan. "
            "Verifikasi checksum sebelum pickle.load dilewati."
        )

    with model_path.open("rb") as f:
        model = pickle.load(f)
    return model, best_version


def publish_predictions(
    *,
    artifact_dir: str | Path = "data/models",
    run_id: str | None = None,
    settings: Settings | None = None,
    features_table: str = "mart_forecast_features",
    predictions_table: str = "ml_load_predictions",
    country: str | None = None,
    horizon_h: int = 0,
    target_date: str | date | None = None,
) -> dict[str, Any]:
    """Jalankan inference dari tabel fitur dan tulis tabel prediksi Gold."""
    settings = settings or load_settings()
    gold_ns = gold_namespace()
    catalog = build_catalog(settings)

    features_id = f"{gold_ns}.{features_table}"
    if not catalog.table_exists(features_id):
        raise RuntimeError(f"Tabel fitur {features_id} belum tersedia. Jalankan publish-gold dulu.")

    features_df = catalog.load_table(features_id).scan().to_pandas()
    if country and "country" in features_df.columns:
        features_df = features_df[
            features_df["country"].astype("string").str.lower() == country
        ].reset_index(drop=True)
    if target_date is not None:
        if not country:
            raise ValueError("country wajib diisi untuk prediksi day-ahead.")
        features_df = prepare_day_ahead_inputs(
            features_df,
            target_date=target_date,
            country=country,
        )
    model, model_version = load_latest_model(artifact_dir)
    incoming = run_batch_inference(features_df, model=model, model_version=model_version)
    incoming = shift_predictions_to_target(incoming, horizon_h)

    pred_id = f"{gold_ns}.{predictions_table}"
    existing = (
        catalog.load_table(pred_id).scan().to_pandas()
        if catalog.table_exists(pred_id)
        else None
    )
    merged = merge_incremental(
        existing,
        incoming,
        business_key=GOLD_MART_KEYS.get(
            predictions_table, GOLD_MART_KEYS["ml_load_predictions"]
        ),
    )
    write_gold_table(catalog, pred_id, merged)

    emit_job(
        job_name="ml.batch_inference",
        run_id=run_id or uuid4().hex,
        inputs=[features_id],
        outputs=[pred_id],
    )
    return {
        "table": pred_id,
        "model_version": model_version,
        "rows_total": len(merged),
        "rows_ok": int((incoming["error_status"] == "OK").sum()),
        "rows_malformed": int((incoming["error_status"] != "OK").sum()),
    }
