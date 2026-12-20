# F-17: restore destruktif penuh, RTO, RPO, dan Gold tanpa duplikasi

Tanggal: 29 November 2026. Dijalankan di mesin pengembang dengan Podman,
project `eurogrid`, backup `20261129T131810Z`.

## Yang diubah

| Berkas | Perubahan |
| --- | --- |
| `scripts/backup.sh` | Ikut menghentikan `prefect-server` dan mengarsipkan volume `prefect-data` |
| `scripts/restore.sh` | Restore `prefect-data`, kosongkan volume di tempat, jalankan container satu per satu, ukur durasi restore |
| `docs/evidence/2026-11-29-restore-rto-rpo.md` | Bukti uji ini |

Kegagalan yang ditemukan saat uji dan sudah diperbaiki:

1. `podman volume rm --force` gagal karena container lama dari project sebelumnya
   masih mereferensikan volume. Solusinya mengosongkan isi volume di tempat,
   bukan menghapus volume.
2. `podman start` untuk beberapa container sekaligus berhenti total bila satu
   container tidak ada. Solusinya memeriksa dan menyalakan satu per satu.
3. Pemeriksaan checksum `garage-meta/db.sqlite` dan WAL gagal karena SQLite
   berubah saat Garage hidup. Solusinya memakai `PRAGMA integrity_check` untuk
   database tersebut, sedangkan berkas objek Garage tetap dibandingkan md5.
4. `trino` di dalam container memakai port 8080 secara bawaan, sedangkan server
   berjalan di 8081. Pemeriksaan kesiapan sekarang memakai `--server`.

## Rehearsal non-destruktif

Sebelum stack dihapus, script membandingkan backup dengan kondisi live:

```text
checksum manifest: OK
Postgres iceberg, mlflow, metabase: semua tabel cocok
garage-meta + garage-data + mlflow-data OK (4095 berkas)
garage-meta/db.sqlite integrity_check: ok
prefect.db integrity_check: ok
```

Tabel Metabase yang volatil (heartbeat Quartz, riwayat login) dibandingkan per
jumlah baris, bukan isi. Berkas `-shm` dan `garage-meta/db.sqlite*` diperiksa
dengan integrity check karena berubah saat aplikasi hidup.

## Backup

```text
direktori : ~/Backups/eurogrid/20261129T131810Z
waktu UTC : 2026-11-29T13:18:10Z
durasi    : 73 detik
isi       : garage.tar 86M, prefect.tar 9.2M, iceberg.dump, mlflow.dump,
            mlflow.tar, metabase.dump, manifest.md5
```

## Restore destruktif

Perintah:

```bash
CONFIRM=yes scripts/restore.sh ~/Backups/eurogrid/20261129T131810Z --force
```

Hasil:

```text
RESTORE DESTRUKTIF: hentikan stack, kosongkan volume/database, isi dari backup
restore destruktif selesai dalam 88 detik; stack dinyalakan
```

RTO terukur 88 detik sampai Trino siap menerima `SELECT 1`. Target di ADR-05
adalah 30 menit, jadi restore ini jauh di bawah target.

## RPO

Backup diambil 2026-11-29T13:18:10Z. Data Gold terakhir yang tercatat dibuat
2026-11-23T04:01:28Z dan tidak ada penulisan baru setelah itu. Setelah restore,
isi Gold identik dengan sebelum backup, jadi data committed yang hilang pada uji
ini 0 detik. Target ADR-05 adalah 24 jam untuk batch dan 5 menit untuk stream.

## Gold sebelum dan sesudah restore

Angka diambil dari Trino, dibandingkan sebelum backup dan sesudah restore:

| Tabel | Baris | Jumlah kolom nilai | Cap waktu |
| --- | --- | --- | --- |
| `mart_hourly_mix` | 10.584 | 75.133.710,05 | 2026-11-23 04:01:28 UTC |
| `mart_daily_price` | 22 | 5.133,088 | 2026-11-23 04:01:28 UTC |
| `mart_forecast_features` | 504 | 29.406.530,25 | 2026-11-23 04:01:28 UTC |
| `ml_load_predictions` | 504 | 27.956.795,524 | 2026-11-23 04:01:31 UTC |

Perbandingan JSON sebelum dan sesudah restore menghasilkan `identik`. Prefect
juga memulihkan tiga deployment:

```text
bronze-daily/production
gold-daily/production
silver-daily/production
```

## Pipeline melanjutkan tanpa duplikasi Gold

Setelah restore, `publish-gold` dijalankan ulang:

```bash
uv run --extra iceberg eurogrid publish-gold
durasi: 7 detik
```

Jumlah baris dan jumlah nilai keempat tabel tetap sama. Hanya `updated_at` yang
berubah karena tabel ditulis ulang. Artinya pipeline Gold dapat melanjutkan dari
Silver hasil restore tanpa menggandakan baris.

## Keterbatasan

- Pada uji 29 November 2026, Redpanda dan offset consumer tidak termasuk backup.
  Kode `scripts/backup.sh` sekarang mengarsipkan volume `redpanda-data`, tetapi
  uji restore destruktif ulang untuk volume itu belum dilakukan.
- Pada uji 29 November 2026, state alert, Prometheus, Grafana, dan Marquez tidak
  termasuk backup. Kode sekarang mengarsipkan `prometheus-data`,
  `grafana-data`, `alertmanager-data`, `alerts-data`, dan `marquez.dump`.
  Kembali, uji destruktif khusus komponen tambahan itu belum dijalankan.
- Dashboard dan API tidak menyimpan state, jadi cukup dinyalakan ulang.
- RPO diukur pada snapshot tanpa penulisan baru setelah backup. Uji dengan
  penulisan aktif belum dilakukan.
- Container `eurogrid-mlflow` sempat terhapus oleh percobaan restore pertama yang
  gagal, lalu dibuat ulang dengan `podman-compose up -d mlflow`. Pada lingkungan
  normal semua container sudah ada.
