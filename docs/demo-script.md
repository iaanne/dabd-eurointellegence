# Demo lima menit

Panduan singkat untuk merekam video demo atau presentasi langsung.

## Persiapan

```bash
podman-compose -p eurogrid up -d
make trino-up
make prefect-deploy
make dashboard-up
make api-up
make monitoring-up
```

Buka tab:

- Dashboard: http://127.0.0.1:8501
- API: http://127.0.0.1:8000/docs
- Prefect: http://localhost:4200
- Grafana: http://127.0.0.1:3001
- Marquez: http://127.0.0.1:3002

Jika Gold belum terisi, jalankan:

```bash
make prefect-run
make stream-publish
make publish-gold
```

## Alur demo

### 1. Arsitektur, 40 detik

Tunjukkan `docs/architecture.md` atau diagram di README. Sebutkan dua jalur:
batch Prefect dan stream Redpanda, bertemu di Bronze, Silver, dan Gold.

### 2. Trino dan Gold, 60 detik

```bash
make trino-query Q="SELECT COUNT(*) FROM iceberg.gold.mart_hourly_mix"
make trino-query Q="SELECT * FROM iceberg.gold.mart_forecast_features LIMIT 3"
make trino-query Q="SELECT * FROM iceberg.gold.ml_load_predictions LIMIT 3"
```

Sebutkan tiga mart, tabel prediksi, dan sepuluh query di
`docs/evidence/2026-11-30-gold-10-queries.md`.

### 3. Dashboard, 60 detik

Buka dashboard Streamlit. Tunjukkan:

- empat metrik: harga, beban puncak, porsi terbarukan, galat prediksi;
- lima grafik, termasuk rekonsiliasi Energy-Charts dan ENTSO-E;
- filter tanggal, negara, zona;
- tabel freshness;
- refresh otomatis 60 detik.

### 4. API, 60 detik

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"viewer","password":"viewer"}' | jq -r .access_token)

curl -s "http://127.0.0.1:8000/v1/price/daily?start=2026-11-16&end=2026-11-22" \
  -H "Authorization: Bearer $TOKEN"
```

Tunjukkan viewer mendapat 403 di `/v1/admin/audit`, lalu admin berhasil.
Tunjukkan `data/audit/api.jsonl`.

### 5. Alert, 30 detik

Buka Grafana dan Alertmanager. Sebutkan tiga bukti alert: exporter down, job
gagal, dan lag stream, masing-masing firing lalu resolved.

### 6. Backup dan restore, 40 detik

Sebutkan RTO 88 detik, RPO 0 pada snapshot, dan bukti
`docs/evidence/2026-11-29-restore-rto-rpo.md`. Tunjukkan direktori backup:

```bash
ls ~/Backups/eurogrid/<timestamp>
```

### 7. Penutup, 30 detik

Sebutkan batasan: stream hanya DE_LU, artefak model di `data/models`, backup
belum mencakup Redpanda dan monitoring, dan API belum punya rate limit.

## Catatan pengambilan gambar

- Jalankan dengan resolusi minimal 1600x900.
- Tutup notifikasi dan jendela lain.
- Gunakan rentang tanggal yang ada datanya, misalnya 16 sampai 22 November.
- Pastikan `podman ps` menunjukkan container berstatus healthy sebelum merekam.
