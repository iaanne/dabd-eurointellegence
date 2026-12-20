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

## Pembaruan kedua 2026-11-29: setelah tabel stream

Clone diulang setelah pekerjaan stream masuk (sink Iceberg, katalog 14 dataset,
metrik publik Redpanda).

```text
commit: a49d9bb
uv sync --extra dev
112 passed in 28.43s
```

Kenaikannya dari 106: lima tes pemetaan sink stream di `tests/test_stream_sink.py`
dan satu tes konfigurasi Redpanda di `tests/test_observability.py`.

Soal angka 156 yang disebut dalam review: tidak ada perintah di repo ini yang
menghasilkan 156. `pytest` mencacah 112 item pada commit ini, dan 106 pada commit
sebelum pekerjaan stream. Angka 156 tidak ditulis di dokumen ini karena tidak ada
hasil pemeriksaan yang mendukungnya; kalau angka itu berasal dari perintah atau
cabang lain, perintahnya perlu disebutkan dulu supaya bisa diperiksa.

## Pembaruan ketiga 2026-11-30: rebase dan clone dari GitHub

`nad` diperiksa lagi setelah PR #7 dibuka. Rebase di atas `origin/main` tidak
mengubah commit karena branch sudah berada di atas `62fd74a`:

```text
git rebase origin/main
Current branch nad is up to date.
```

Clone bersih diambil dari GitHub, bukan dari working tree, pada commit `003e8a8`:

```text
git clone --branch nad https://github.com/iaanne/dabd-eurointellegence.git
cd clone-nad-2026-11-30
uv sync --extra dev
uv run pytest
112 passed in 34.28s
```

`pytest` mencacah 112 fungsi tes pada commit ini. Angka 158 yang disebut dalam
review tidak dapat direproduksi: gabungan nama tes dari kelima branch tetap 112,
dan tidak ada perintah di repo ini yang menghasilkan 158.



## Pembaruan ketiga 2026-11-30: clone branch hasil merge

Clone baru dibuat dari branch `feat/lokal-30nov` setelah dashboard, API, sink
stream, bukti ML, dan perbaikan restore masuk.

```bash
git clone --branch feat/lokal-30nov git@github.com:iaanne/dabd-eurointellegence.git
cd eurogrid-clone-final
uv sync --extra dev
uv run pytest
```

Hasil:

```text
commit: 30edef0
uv sync --extra dev: berhasil
161 passed in 7.06s
```

Angka 161 sudah mencakup tes dashboard, API, autentikasi, konsolidasi stream,
sink Iceberg, healthcheck, dan restore. Dokumen sebelumnya yang menyebut 112
berlaku untuk branch `nad` sebelum branch ini digabung.

## Pembaruan 19 Desember 2026

Clone bersih `main` pada commit `66cb853` lulus 168 tes. Bukti lengkap ada di
`docs/evidence/2026-12-19-clone-bersih-main.md`. Angka 161 di atas berlaku untuk
commit `30edef0`, bukan untuk `main` sekarang.
