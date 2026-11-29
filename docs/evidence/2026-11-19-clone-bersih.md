# Bukti: tes jalan dari clone bersih

Tanggal: 2026-11-19. Pemilik: Nad (F-18, bagian yang tidak bergantung pada Gold,
Trino, Redpanda, Metabase, atau MLflow).

## Langkah yang diuji

```powershell
git clone --branch nad <repo> C:\Users\ASUS\AppData\Local\Temp\opencode\clone-nad
cd C:\Users\ASUS\AppData\Local\Temp\opencode\clone-nad
uv sync --extra dev
uv run pytest
```

Clone tidak membawa `.env`, `data/`, atau `.venv`. Semua tes berjalan tanpa
container dan tanpa jaringan.

## Hasil

```text
........................................................................ [ 85%]
............                                                             [100%]
84 passed
```

## Masalah yang ditemukan dan diperbaiki

Percobaan pertama gagal:

```text
flows\bronze_daily.py:13: ModuleNotFoundError: No module named 'prefect'
FAILED tests/test_prefect_yaml.py::test_parameter_deployment_ada_di_fungsi_flow
```

`dev` extra tidak memasang Prefect, padahal tes membaca `flows/`. Sekarang
`pyproject.toml` menaruh `prefect>=3` di extra `dev`; setelah itu clone bersih
lulus 84 tes.

## Catatan

- `make test` tetap `uv run pytest`; bila `make` tidak ada di Windows,
  perintahnya dijalankan langsung. README memuat keduanya.
- Makefile tetap memakai Podman sesuai keputusan tim; tidak diubah ke Docker.
- Yang belum bisa dibuktikan: satu perintah compose untuk seluruh stack, karena
  Trino, Redpanda, Metabase, FastAPI, dan MLflow belum ada di `compose.yaml`.

## Pembaruan 2026-11-29

Clone baru dijalankan lagi setelah Gold dan ML masuk ke `nad`.

```powershell
git clone <repo lokal> C:\Users\ASUS\AppData\Local\Temp\opencode\clone-nad-2026-11-29
cd C:\Users\ASUS\AppData\Local\Temp\opencode\clone-nad-2026-11-29
git checkout nad
uv sync --extra dev
uv run pytest
```

Hasil:

```text
commit: 73bbee5
uv: uv 0.10.7 (08ab1a344 2026-02-27)
106 passed in 57.31s
```

Jumlah tes naik dari 84 menjadi 106 karena Gold, query Trino, ML, streaming, dan
lineage menambah berkas tes. Angka 156 yang disebut dalam review tidak cocok
dengan hasil `pytest` di repo ini; yang terhitung 106.

`make` tidak terpasang di mesin ini, jadi `uv run pytest` dijalankan langsung;
isinya sama dengan target `test` di Makefile.

Catatan lama bahwa Trino, Redpanda, MLflow, dan Metabase belum ada di
`compose.yaml` sudah tidak berlaku: keempatnya ada sekarang, walaupun Trino,
Redpanda, dan MLflow belum dijalankan saat pemeriksaan ini.

