# F-14: metrik, log JSON, dan dashboard

Tanggal: 18 November 2026. Dijalankan di mesin pengembang, Docker Compose proyek `eurogrid`.

## Yang dibangun

| Bagian | Berkas | Isi |
| --- | --- | --- |
| Exporter metrik | `src/eurogrid/observability/exporter.py` | Proses kecil yang membaca katalog Iceberg dan API Prefect, lalu menyajikan `/metrics` di port 9101 |
| Ringkasan metrik | `src/eurogrid/observability/metrics.py` | Fungsi murni: hitung status flow, durasi, jumlah baris dari snapshot, kesegaran, dan laporan mutu terakhir |
| Log JSON | `src/eurogrid/observability/logging.py` | Formatter satu baris dengan `timestamp`, `severity`, `service`, `run_id` |
| Prometheus | `infra/prometheus/prometheus.yml` | Menjaring `metrics-exporter`, `node-exporter`, dan dirinya sendiri tiap 30 detik |
| Grafana | `infra/grafana/provisioning`, `infra/grafana/dashboards/eurogrid.json` | Datasource otomatis dan dashboard `EuroGrid Pipeline` (10 panel) |
| Compose | `compose.yaml` | Layanan `metrics-exporter`, `prometheus`, `node-exporter`, `grafana` |
| Flow | `flows/bronze_daily.py`, `flows/silver_daily.py` | Memasang log JSON sejak modul dimuat, lalu menambahkan `run_id` saat flow mulai |

## Metrik yang tersedia

| Metrik | Label | Arti |
| --- | --- | --- |
| `eurogrid_table_rows` | `table`, `layer` | Jumlah baris tiap tabel Bronze/Silver |
| `eurogrid_table_freshness_seconds` | `table`, `layer` | Umur snapshot terakhir |
| `eurogrid_quarantine_rows` | `dataset` | Baris karantina hasil run Silver |
| `eurogrid_silver_rows_failed` | `dataset` | Baris gagal validasi pada laporan mutu terakhir |
| `eurogrid_silver_gate_blocked` | `dataset` | 1 bila quality gate memblokir Gold |
| `eurogrid_flow_runs` | `flow`, `state` | Jumlah run yang terlihat di API Prefect |
| `eurogrid_flow_last_success_timestamp_seconds` | `flow` | Waktu sukses terakhir |
| `eurogrid_flow_last_duration_seconds` | `flow` | Durasi run terakhir |
| `eurogrid_flow_last_run_state` | `flow`, `state` | Status run terakhir |
| `eurogrid_exporter_scrape_errors_total` | `source` | Siklus pengambilan yang gagal (`catalog`, `quality`, `prefect`) |
| `eurogrid_exporter_last_scrape_timestamp_seconds` | - | Waktu siklus terakhir berhasil |

## Bukti

Target Prometheus, semuanya `up`:

```text
eurogrid   up
node       up
prometheus up
```

Kueri `eurogrid_table_rows` mengembalikan 16 seri, di antaranya:

```text
bronze.energy_charts_price             8644
bronze.energy_charts_public_power    181524
bronze.entsoe_actual_load              8640
bronze.open_meteo_weather_hourly       8640
silver.entsoe_actual_load              8640
silver.entsoe_actual_load_quarantine      0
```

`eurogrid_silver_gate_blocked` = 0 untuk keempat dataset, sesuai laporan mutu terakhir.

Grafana menyajikan datasource `Prometheus` (`http://prometheus:9090`) dan dashboard
`EuroGrid Pipeline` (uid `eurogrid-pipeline`) tanpa perlu login, karena mode anonim
viewer dinyalakan.

Contoh log JSON dari flow:

```json
{"timestamp": "2026-11-18T16:45:03.364Z", "severity": "INFO", "service": "eurogrid-demo", "logger": "httpx", "message": "HTTP Request: POST ...", "run_id": "45fa8c74-9a80-4bc1-a0fd-d2ba13116b90"}
```

Logger `httpx`, `httpcore`, dan `urllib3` diturunkan ke WARNING supaya log tidak
dipenuhi permintaan HTTP rutin.

## Cara memeriksa sendiri

```powershell
docker compose -p eurogrid ps
curl.exe -s http://127.0.0.1:9101/metrics | Select-String eurogrid_table_rows
curl.exe -s "http://127.0.0.1:9090/api/v1/targets"
```

Buka http://127.0.0.1:3000 lalu pilih dashboard `EuroGrid Pipeline`.

## Batasan

- `node-exporter` memakai mount `/:/host:ro` tanpa propagasi `rslave`, karena Docker
  Desktop di WSL2 menolak `rslave` dengan galat "not a shared or slave mount".
- Dashboard memakai data yang tersedia saat ini; panel karantina akan mendatar di nol
  selama data Bronze tetap bersih.
- Metrik jumlah baris memakai ringkasan snapshot Iceberg. Bila ringkasan tidak memuat
  `total-records`, exporter menghitung langsung dengan memindai tabel.

## F-15: tiga alert dan buktinya

Aturan ada di `infra/prometheus/alerts.yml`, penerima di `infra/alertmanager/alertmanager.yml`,
dan penampung riwayat di `infra/alerts/sink.py`. Kanal notifikasi lokal berupa webhook,
karena proyek belum punya email atau Slack.

| Alert | Ambang | Jendela | Severity | Pemilik | Kanal |
| --- | --- | --- | --- | --- | --- |
| `EuroGridFlowRunFailed` | status run terakhir `FAILED`/`CRASHED` | 1 menit | critical | nad | webhook lokal |
| `EuroGridDataStale` | snapshot Bronze lebih tua dari 172.800 detik (48 jam) | 30 menit | warning | nad | webhook lokal |
| `EuroGridNodeCpuHigh` | CPU host di atas 85% | 5 menit | warning | nad | webhook lokal |
| `EuroGridNodeMemoryLow` | memori tersedia di bawah 10% | 5 menit | critical | nad | webhook lokal |
| `EuroGridExporterDown` | `up{job="eurogrid"} == 0` | 2 menit | warning | nad | webhook lokal |
| `EuroGridStreamLagHigh` | `redpanda_kafka_consumer_group_lag_sum` di atas 5.000 pesan | 15 menit | warning | nad | webhook lokal |

Dua alert resource (`EuroGridNodeMemoryLow` dan `EuroGridExporterDown`) adalah
tambahan: satu untuk resource kritis yang lebih spesifik (memori), satu untuk
keandalan pengukuran itu sendiri.

`EuroGridStreamLagHigh` melengkapi syarat F-15 "lag stream tinggi". Nama metrik
diambil dari daftar metrik publik Redpanda (endpoint `/public_metrics`, awalan
`redpanda_`), bukan tebakan. Metrik itu hanya muncul bila dua syarat terpenuhi:
properti klaster `enable_consumer_group_metrics` memuat `consumer_lag`, dan ada job
scrape `redpanda` dengan `metrics_path: /public_metrics` ke port 9644. Karena
Redpanda belum ada di `compose.yaml` dan belum ada kelompok konsumen, alert ini
diam: tanpa seri metrik, aturan tidak pernah bernilai benar. Ambang 5.000 pesan
masih awal dan ditinjau setelah stream berjalan.

`promtool check rules` menerima berkas aturan (6 rules) dan `amtool check-config`
menerima konfigurasi Alertmanager.

### Bukti alert menyala lalu pulih

`metrics-exporter` dihentikan pada 17:10:39 UTC. Hasilnya:

```text
17:11:29  Prometheus : EuroGridExporterDown pending
17:13:29  Prometheus : EuroGridExporterDown firing
17:13:39  Alertmgr   : EuroGridExporterDown active
17:13:39  Sink       : firing  EuroGridExporterDown [warning/nad/webhook-lokal]
17:15:39  Sink       : resolved EuroGridExporterDown
```

Setelah exporter dinyalakan lagi, Prometheus menandai alert selesai dan Alertmanager
mengirim event `resolved` karena `send_resolved: true`. Baris-baris itu tersimpan di
`/data/alerts.jsonl` dalam volume `alerts-data` dan bisa dibaca lewat
http://127.0.0.1:8080/alerts.

### Pengecekan visual dashboard

Dashboard dibuka di browser pada http://127.0.0.1:3000/d/eurogrid-pipeline dan
diperiksa panel demi panel. Nilai yang terlihat saat pemeriksaan: kualitas gate
diblokir 0, umur sukses terakhir 31,9 menit, error scrape 0, tabel Bronze 8.640-181.524
baris, karantina 0, kesegaran tabel naik dari 47 menit, status run terakhir per flow,
CPU dan memori host bergerak. Dua panel sempat diperbaiki setelah terlihat di layar:
panel error menampilkan "No data" (diganti dengan `... or vector(0)`) dan legenda
tabel terlalu ramai karena ikut menampilkan tabel bantuan (disaring dengan
`table!~".*_quality_report|.*_quarantine"`).

## Pembaruan 2026-11-29: alert lag stream dan bukti alert job gagal

### Aturan lag stream

`EuroGridStreamLagHigh` memakai metrik publik Redpanda:

```yaml
expr: redpanda_kafka_consumer_group_lag_sum{redpanda_group!~"^_"} > 5000
for: 15m
```

Dua syarat supaya metrik ini ada, keduanya sudah dipasang:

* `infra/prometheus/prometheus.yml` menjaring `redpanda:9644` dengan
  `metrics_path: /public_metrics` (bukan `/metrics`, yang berisi metrik internal
  berawalan `vectorized_`).
* `redpanda-topics` menyetel properti klaster
  `enable_consumer_group_metrics=["consumer_lag","group","partition"]` lewat
  Admin API `PUT /v1/cluster_config`. Properti ini milik klaster, jadi tidak bisa
  diberikan sebagai flag `redpanda start` (flag itu hanya untuk konfigurasi node).

### Alert lag stream: firing lalu resolved

Uji dilakukan dengan menghentikan konsumen `eurogrid-streaming-consumer`, lalu
mengirim 6.000 event ke topik `entsoe.actual_load`. Lag terukur 6.000 pesan pada
grup `eurogrid-bronze-writer`. Waktu UTC 2026-11-29:

| Waktu | Kejadian | Sumber |
| --- | --- | --- |
| 15:39:59 | `EuroGridStreamLagHigh` pending (lag 6.000) | Prometheus |
| 15:54:59 | alert firing | Prometheus |
| 15:55:09 | notifikasi `firing` diterima | alert sink |
| 15:56:0x | konsumen dinyalakan lagi, lag turun ke 0 | Redpanda |
| 15:56:59 | alert selesai | Prometheus |
| 15:57:09 | notifikasi `resolved` diterima | alert sink |

Baris sink yang tersimpan:

```json
{"received_at": "2026-11-29T15:55:09.449Z", "status": "firing", "alertname": "EuroGridStreamLagHigh", "severity": "warning", "summary": "Lag stream eurogrid-bronze-writer di atas 5.000 pesan selama 15 menit", ...}
{"received_at": "2026-11-29T15:57:09.437Z", "status": "resolved", "alertname": "EuroGridStreamLagHigh", "severity": "warning", ...}
```

Ambang 5.000 pesan masih awal; angka itu dipilih supaya lebih besar dari satu
siklus flush konsumen dan ditinjau setelah volume stream nyata terkumpul.

### Alert job gagal: firing lalu resolved

Kegagalan dibuat sengaja dengan menjalankan `silver-daily` memakai dataset yang
tidak ada:

```text
parameters: {"datasets": ["energi"]}
ValueError: Dataset Silver tidak dikenal: energi.
```

Urutan yang tercatat, waktu UTC 2026-11-29:

| Waktu | Kejadian | Sumber |
| --- | --- | --- |
| 14:46:02 | run `silver-daily` masuk SCHEDULED | Prefect |
| 14:48:32 | run FAILED (`ValueError` di atas) | Prefect |
| 14:50:03 | `EuroGridFlowRunFailed` pending | Prometheus |
| 14:51:03 | `EuroGridFlowRunFailed` firing | Prometheus |
| 14:51:09 | notifikasi `firing` diterima | alert sink |
| 14:51:55 | run `silver-daily` berikutnya COMPLETED | Prefect |
| 14:53:07 | alert tidak lagi ada di Prometheus | Prometheus |
| 14:53:09 | notifikasi `resolved` diterima | alert sink |

Baris sink yang tersimpan:

```json
{"received_at": "2026-11-29T14:51:09.572Z", "status": "firing", "alertname": "EuroGridFlowRunFailed", "summary": "Flow silver-daily gagal pada run terakhir", ...}
{"received_at": "2026-11-29T14:53:09.576Z", "status": "resolved", "alertname": "EuroGridFlowRunFailed", "summary": "Flow silver-daily gagal pada run terakhir", ...}
```

Jadi tiga tipe alert wajib F-15 sekarang punya bukti: `EuroGridExporterDown`
(2026-11-18), `EuroGridFlowRunFailed` (2026-11-29 pagi), dan
`EuroGridStreamLagHigh` (2026-11-29 sore).

### Keadaan saat pemeriksaan

`EuroGridFlowRunFailed` untuk `bronze-daily` sedang firing sejak 14:30 UTC karena
sumber Energy-Charts tidak bisa dihubungi: `ConnectError: Connection refused`
dari worker, dan `https://api.energy-charts.info` juga timeout dari host.
Kegagalannya bukan di kode proyek; alert tetap firing sampai sumber pulih dan
Bronze berhasil ditulis lagi.

