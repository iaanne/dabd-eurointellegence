from __future__ import annotations

from pathlib import Path
from typing import Any

from ..bronze.warehouse import build_catalog
from ..config import load_settings
from ..gold.warehouse import gold_namespace
from .experiment import run_experiments
from .inference import publish_predictions

COUNTRIES = ("de", "nl")


def train_day_ahead_models(
    *,
    artifact_dir: str | Path = "data/models",
    test_ratio: float = 0.2,
    seed: int = 42,
) -> dict[str, Any]:
    catalog = build_catalog(load_settings())
    table_id = f"{gold_namespace()}.mart_forecast_features_24h"
    if not catalog.table_exists(table_id):
        raise RuntimeError(
            f"Tabel fitur {table_id} belum tersedia. Jalankan publish-gold dulu."
        )

    features_df = catalog.load_table(table_id).scan().to_pandas()
    reports: dict[str, Any] = {}
    for country in COUNTRIES:
        country_features = features_df[
            features_df["country"].astype("string").str.lower() == country
        ]
        if country_features.empty:
            continue
        report = run_experiments(
            country_features.reset_index(drop=True),
            artifact_dir=Path(artifact_dir) / "day_ahead" / country,
            experiment_name="eurogrid-load-dayahead",
            test_ratio=test_ratio,
            seed=seed,
        )
        reports[country] = report.to_dict()
    if not reports:
        raise ValueError(f"Tidak ada fitur day-ahead untuk negara {', '.join(COUNTRIES)}.")
    return reports


def predict_day_ahead(
    *,
    target_date: str,
    artifact_dir: str | Path = "data/models",
) -> dict[str, Any]:
    summaries: dict[str, Any] = {}
    for country in COUNTRIES:
        country_artifacts = Path(artifact_dir) / "day_ahead" / country
        if not (country_artifacts / "latest_report.json").is_file():
            continue

        common = {
            "artifact_dir": country_artifacts,
            "predictions_table": "ml_load_predictions_day_ahead",
            "country": country,
            "horizon_h": 24,
        }
        historical = publish_predictions(
            features_table="mart_forecast_features_24h",
            **common,
        )
        forward = publish_predictions(
            features_table="mart_forecast_features",
            target_date=target_date,
            **common,
        )
        summaries[country] = {
            "historical": historical,
            "forecast": forward,
        }

    if not summaries:
        raise FileNotFoundError(
            "Model day-ahead belum tersedia. Jalankan train-day-ahead dulu."
        )
    return {"target_date": target_date, "countries": summaries}


def run_day_ahead_pipeline(
    *,
    target_date: str,
    artifact_dir: str | Path = "data/models",
) -> dict[str, Any]:
    trained = train_day_ahead_models(artifact_dir=artifact_dir)
    predicted = predict_day_ahead(target_date=target_date, artifact_dir=artifact_dir)
    return {"training": trained, "predictions": predicted}
