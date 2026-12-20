# Clone bersih `main` dan 168 tes

Tanggal: 19 Desember 2026. Commit: `66cb853def4021a4ec8ab819681f7fe4678cc22c`
(`main`). Repositori: `/home/archian/Kuliah/Semester5/DABD/eurointelligence`.

## Perintah

```bash
rm -rf /tmp/opencode/eurogrid-clean
git clone --no-local /home/archian/Kuliah/Semester5/DABD/eurointelligence \
  /tmp/opencode/eurogrid-clean
cd /tmp/opencode/eurogrid-clean
uv sync --extra dev
uv run pytest -o addopts='' -q
```

Clone tidak membawa `.env`, `data/`, atau `.venv`. Tes dijalankan tanpa
container, tanpa jaringan, dan tanpa data Gold lokal.

## Hasil

```text
uv sync --extra dev: berhasil
168 passed, 1 warning in 2.68s
```

Peringatan yang tersisa berasal dari dependensi, bukan dari kode proyek:

```text
StarletteDeprecationWarning: Using `httpx` with `starlette.testclient`
is deprecated; install `httpx2` instead.
```

Opsi `-o addopts=''` dipakai agar ringkasan jumlah tes tercetak. Perintah
`uv run pytest -q` biasa juga selesai dengan kode keluar 0, tetapi ringkasan
jumlah tes tidak tampil pada keluaran yang ditangkap.

## Catatan

- Angka 168 tes berlaku untuk commit `66cb853`. Dokumen
  `2026-11-19-clone-bersih.md` mencatat 161 tes pada commit `30edef0`; angka itu
  berlaku untuk commit lama, bukan untuk `main` sekarang.
- Tidak ada kegagalan tes yang disembunyikan. Satu-satunya keluaran tambahan
  adalah peringatan deprecation di atas.