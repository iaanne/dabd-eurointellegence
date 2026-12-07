from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Sequence

import httpx

from .config import load_settings
from .ingest import (
    ingest_energy_charts,
    ingest_entsoe,
    ingest_weather,
    resolve_window,
)
from .inspect import (
    find_batches,
    format_batch_table,
    format_frame,
    load_batch_frame,
    newest_batch,
)
from .sources import energy_charts, entsoe, open_meteo


def _default_dates(days: int = 7) -> tuple[str, str]:
    return resolve_window(days)


def _ingest_energy_charts(args: argparse.Namespace) -> dict[str, Any]:
    return ingest_energy_charts(
        dataset=args.dataset,
        start=args.start,
        end=args.end,
        country=args.country,
        bzn=args.bzn,
    )


def _ingest_weather(args: argparse.Namespace) -> dict[str, Any]:
    variables = tuple(item.strip() for item in args.variables.split(",") if item.strip())
    return ingest_weather(
        start=args.start,
        end=args.end,
        location=args.location,
        country=args.country,
        latitude=args.latitude,
        longitude=args.longitude,
        variables=variables,
    )


def _ingest_entsoe(args: argparse.Namespace) -> dict[str, Any]:
    return ingest_entsoe(
        dataset=args.dataset,
        start=args.start,
        end=args.end,
        bidding_zone=args.bzn,
        country=args.country,
    )


def _publish_iceberg(args: argparse.Namespace) -> dict[str, Any]:
    try:
        from .bronze.warehouse import publish_bronze
    except ImportError as exc:  # pragma: no cover - hanya saat extra belum dipasang
        raise ValueError(
            "PyIceberg belum terpasang. Jalankan `uv sync --extra iceberg`."
        ) from exc

    results = publish_bronze(only=args.table or None)
    return {"tables": [result.to_dict() for result in results]}


def _sync_bronze(args: argparse.Namespace) -> dict[str, Any]:
    try:
        from .bronze.warehouse import upload_bronze
    except ImportError as exc:  # pragma: no cover - hanya saat extra belum dipasang
        raise ValueError(
            "PyArrow belum terpasang. Jalankan `uv sync` lebih dulu."
        ) from exc

    return upload_bronze()


def _publish_stream(args: argparse.Namespace) -> dict[str, Any]:
    try:
        from .streaming.sink import publish_stream
    except ImportError as exc:  # pragma: no cover - hanya saat extra belum dipasang
        raise ValueError(
            "PyIceberg belum terpasang. Jalankan `uv sync --extra iceberg`."
        ) from exc

    return publish_stream(path=args.path)


def _publish_gold(args: argparse.Namespace) -> dict[str, Any]:
    try:
        from .gold.warehouse import publish_gold
    except ImportError as exc:  # pragma: no cover - hanya saat extra belum dipasang
        raise ValueError(
            "PyIceberg belum terpasang. Jalankan `uv sync --extra iceberg`."
        ) from exc

    results = publish_gold(
        start_date=args.start,
        end_date=args.end,
        skip_quality_gate=args.skip_quality_gate,
    )
    return {"tables": [result.to_dict() for result in results]}


def _train_ml(args: argparse.Namespace) -> dict[str, Any]:
    from .bronze.warehouse import build_catalog
    from .gold.warehouse import gold_namespace
    from .ml.experiment import run_experiments

    catalog = build_catalog(load_settings())
    features_id = f"{gold_namespace()}.mart_forecast_features"
    features_df = catalog.load_table(features_id).scan().to_pandas()
    features_df = features_df[
        features_df["country"].astype("string").str.lower() == "de"
    ].reset_index(drop=True)
    report = run_experiments(
        features_df,
        artifact_dir=args.artifact_dir,
        test_ratio=args.test_ratio,
        seed=args.seed,
    )
    return report.to_dict()


def _predict_ml(args: argparse.Namespace) -> dict[str, Any]:
    from .ml.inference import publish_predictions

    return publish_predictions(artifact_dir=args.artifact_dir, country="de")


def _train_day_ahead(args: argparse.Namespace) -> dict[str, Any]:
    from pathlib import Path

    from .bronze.warehouse import build_catalog
    from .config import load_settings
    from .gold.warehouse import gold_namespace
    from .ml.experiment import run_experiments

    catalog = build_catalog(load_settings())
    table = f"{gold_namespace()}.mart_forecast_features_24h"
    features_df = catalog.load_table(table).scan().to_pandas()
    hasil: dict[str, Any] = {}
    for country in ("de", "nl"):
        sub = features_df[
            features_df["country"].astype("string").str.lower() == country
        ]
        if sub.empty:
            continue
        report = run_experiments(
            sub.reset_index(drop=True),
            artifact_dir=Path(args.artifact_dir) / "day_ahead" / country,
            experiment_name="eurogrid-load-dayahead",
            test_ratio=args.test_ratio,
            seed=args.seed,
        )
        hasil[country] = report.to_dict()
    return hasil


def _predict_day_ahead(args: argparse.Namespace) -> dict[str, Any]:
    from pathlib import Path

    from .ml.inference import publish_predictions

    hasil: dict[str, Any] = {}
    for country in ("de", "nl"):
        hasil[country] = publish_predictions(
            artifact_dir=Path(args.artifact_dir) / "day_ahead" / country,
            features_table="mart_forecast_features_24h",
            predictions_table="ml_load_predictions_day_ahead",
            country=country,
            horizon_h=24,
        )
    return hasil


def _gold_query(args: argparse.Namespace) -> int | None:
    from .gold.queries import render_query

    sql = render_query(
        args.name,
        start_date=args.start,
        end_date=args.end,
        country=args.country,
        bzn=args.bzn,
    )
    print(sql)
    return None


def _hash_password(args: argparse.Namespace) -> int | None:
    import getpass

    from .api.passwords import hash_password

    password = args.password
    if not password:
        password = getpass.getpass("Kata sandi: ")
        if password != getpass.getpass("Ulangi kata sandi: "):
            print("Kata sandi tidak sama.", file=sys.stderr)
            return 1
    print(f"{args.username}:{hash_password(password)}:{args.role}")
    return None


def _list_batches(args: argparse.Namespace) -> None:
    settings = load_settings()
    batches = find_batches(settings.data_dir)
    if args.json:
        print(
            json.dumps(
                [batch.to_dict() for batch in batches],
                indent=2,
                ensure_ascii=False,
            )
        )
        return
    print(format_batch_table(batches))


def _show_batch(args: argparse.Namespace) -> int | None:
    settings = load_settings()
    batches = find_batches(settings.data_dir)

    batch = None
    if args.batch_id:
        batch = next((item for item in batches if item.batch_id == args.batch_id), None)
    else:
        batch = newest_batch(batches, args.dataset)

    if batch is None:
        print(
            f"Batch untuk dataset {args.dataset!r} tidak ditemukan. "
            "Jalankan `eurogrid list` untuk melihat yang tersedia.",
            file=sys.stderr,
        )
        return 1

    frame = load_batch_frame(batch)
    series_column = (
        "series_id"
        if "series_id" in frame.columns
        else "variable"
        if "variable" in frame.columns
        else None
    )
    if args.series and series_column:
        frame = frame[frame[series_column] == args.series]
    columns = [
        column
        for column in ("timestamp_utc", series_column, "value", "unit")
        if column is not None and column in frame.columns
    ]
    frame = frame[columns]
    frame = frame.tail(args.limit) if args.tail else frame.head(args.limit)

    if args.json:
        printable = frame.assign(timestamp_utc=frame["timestamp_utc"].astype(str))
        print(
            json.dumps(
                printable.to_dict(orient="records"),
                indent=2,
                ensure_ascii=False,
                default=str,
            )
        )
        return None

    partition = ",".join(f"{key}={value}" for key, value in batch.partition.items())
    print(
        f"{batch.dataset}  partisi={partition}  batch={batch.batch_id}  "
        f"baris={batch.row_count}"
    )
    print(f"lisensi: {batch.license or '-'}")
    print(format_frame(frame))
    return None


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eurogrid",
        description="Ingest data kelistrikan Eropa ke lapisan Bronze.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    start, end = _default_dates()

    ec = sub.add_parser(
        "ingest-energy-charts",
        help="Ambil data dari Energy-Charts API v2.",
    )
    ec.add_argument(
        "--dataset",
        required=True,
        choices=sorted(energy_charts.SUPPORTED_DATASETS),
    )
    ec.add_argument("--country", default="de", help="Kode negara, contoh de.")
    ec.add_argument("--bzn", default="DE-LU", help="Bidding zone untuk dataset price.")
    ec.add_argument("--start", default=start, help="Tanggal awal, format YYYY-MM-DD.")
    ec.add_argument("--end", default=end, help="Tanggal akhir, format YYYY-MM-DD.")
    ec.set_defaults(handler=_ingest_energy_charts)

    om = sub.add_parser(
        "ingest-weather",
        help="Ambil data cuaca historis dari Open-Meteo.",
    )
    om.add_argument("--location", default="berlin")
    om.add_argument("--country", default="de")
    om.add_argument("--latitude", type=float, default=52.52)
    om.add_argument("--longitude", type=float, default=13.41)
    om.add_argument(
        "--variables",
        default=",".join(open_meteo.DEFAULT_VARIABLES),
        help="Daftar variabel dipisah koma.",
    )
    om.add_argument("--start", default=start, help="Tanggal awal, format YYYY-MM-DD.")
    om.add_argument("--end", default=end, help="Tanggal akhir, format YYYY-MM-DD.")
    om.set_defaults(handler=_ingest_weather)

    ee = sub.add_parser(
        "ingest-entsoe",
        help="Ambil beban aktual dari ENTSO-E Transparency Platform.",
    )
    ee.add_argument(
        "--dataset",
        default="actual_load",
        choices=sorted(entsoe.DATASETS),
    )
    ee.add_argument("--country", default="de", help="Kode negara, contoh de.")
    ee.add_argument(
        "--bzn",
        default="10Y1001A1001A82H",
        help="Kode EIC bidding zone, bawaan DE-LU.",
    )
    ee.add_argument("--start", default=start, help="Tanggal awal, format YYYY-MM-DD.")
    ee.add_argument("--end", default=end, help="Tanggal akhir, format YYYY-MM-DD.")
    ee.set_defaults(handler=_ingest_entsoe)

    pub = sub.add_parser(
        "publish-iceberg",
        help="Tulis ulang batch Bronze sebagai tabel Iceberg di Garage.",
    )
    pub.add_argument(
        "--table",
        action="append",
        help="Batasi ke nama tabel tertentu, boleh diulang.",
    )
    pub.set_defaults(handler=_publish_iceberg)

    sync = sub.add_parser(
        "sync-bronze",
        help="Salin batch mentah ke bucket Bronze di Garage.",
    )
    sync.set_defaults(handler=_sync_bronze)

    sp = sub.add_parser(
        "stream-publish",
        help="Terbitkan event stream Redpanda dari Parquet ke Iceberg.",
    )
    sp.add_argument(
        "--path",
        help="Folder Parquet hasil consumer (bawaan data/bronze/entsoe_actual_load).",
    )
    sp.set_defaults(handler=_publish_stream)

    list_parser = sub.add_parser(
        "list",
        help="Tampilkan semua batch Bronze yang tersimpan.",
    )
    list_parser.add_argument("--json", action="store_true", help="Keluarkan JSON.")
    list_parser.set_defaults(handler=_list_batches)

    show_parser = sub.add_parser(
        "show",
        help="Tampilkan contoh baris dari satu batch Bronze.",
    )
    show_parser.add_argument("--dataset", required=True)
    show_parser.add_argument("--series", help="Filter satu series_id.")
    show_parser.add_argument("--batch-id", help="Pilih batch tertentu.")
    show_parser.add_argument("--limit", type=int, default=12)
    show_parser.add_argument(
        "--tail",
        action="store_true",
        help="Ambil baris terakhir, bukan baris awal.",
    )
    show_parser.add_argument("--json", action="store_true", help="Keluarkan JSON.")
    show_parser.set_defaults(handler=_show_batch)

    pg = sub.add_parser(
        "publish-gold",
        help="Bangun dan terbitkan tiga mart Gold ke Iceberg.",
    )
    pg.add_argument("--start", help="Tanggal awal backfill (YYYY-MM-DD).")
    pg.add_argument("--end", help="Tanggal akhir backfill (YYYY-MM-DD).")
    pg.add_argument(
        "--skip-quality-gate",
        action="store_true",
        help="Lewati pemeriksaan status Silver quality gate.",
    )
    pg.set_defaults(handler=_publish_gold)

    tml = sub.add_parser(
        "train-ml",
        help="Latih dua eksperimen model beban dari Gold dan catat ke MLflow.",
    )
    tml.add_argument("--artifact-dir", default="data/models")
    tml.add_argument("--test-ratio", type=float, default=0.2)
    tml.add_argument("--seed", type=int, default=42)
    tml.set_defaults(handler=_train_ml)

    pml = sub.add_parser(
        "predict-ml",
        help="Jalankan scheduled batch inference ke gold.ml_load_predictions.",
    )
    pml.add_argument("--artifact-dir", default="data/models")
    pml.set_defaults(handler=_predict_ml)

    tda = sub.add_parser(
        "train-day-ahead",
        help="Latih model beban 24 jam per negara dari mart fitur horizon 24 jam.",
    )
    tda.add_argument("--artifact-dir", default="data/models")
    tda.add_argument("--test-ratio", type=float, default=0.2)
    tda.add_argument("--seed", type=int, default=42)
    tda.set_defaults(handler=_train_day_ahead)

    pda = sub.add_parser(
        "predict-day-ahead",
        help="Jalankan inference 24 jam ke gold.ml_load_predictions_day_ahead.",
    )
    pda.add_argument("--artifact-dir", default="data/models")
    pda.set_defaults(handler=_predict_day_ahead)

    gq = sub.add_parser(
        "gold-query",
        help="Tampilkan SQL Trino tervalidasi untuk salah satu dari 10 query Gold.",
    )
    gq.add_argument("--name", required=True)
    gq.add_argument("--start", default=start)
    gq.add_argument("--end", default=end)
    gq.add_argument("--country", default="de")
    gq.add_argument("--bzn", default="DE-LU")
    gq.set_defaults(handler=_gold_query)

    hp = sub.add_parser(
        "hash-password",
        help="Buat entri EUROGRID_API_USERS dari satu kata sandi.",
    )
    hp.add_argument("--username", required=True)
    hp.add_argument("--role", choices=("admin", "operator", "viewer"), default="viewer")
    hp.add_argument(
        "--password",
        help="Kata sandi. Kosongkan agar diminta lewat prompt tanpa jejak shell.",
    )
    hp.set_defaults(handler=_hash_password)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        result = args.handler(args)
    except (httpx.HTTPError, ValueError, RuntimeError) as exc:
        print(f"Gagal: {exc}", file=sys.stderr)
        return 1
    if isinstance(result, int):
        return result
    if result is not None:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())