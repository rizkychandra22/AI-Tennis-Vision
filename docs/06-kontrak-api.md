# Kontrak API saat ini

Snapshot kode: **7 Desember 2026**. [Indeks](README.md). Ini mendokumentasikan perilaku aktif, bukan desain API target. Prefix fitur default adalah `/api/v1` dan bisa berubah melalui konfigurasi.

## Daftar endpoint

| Metode | Path default | Fungsi |
| --- | --- | --- |
| GET | `/` | Informasi aplikasi dan URL dokumentasi |
| GET | `/api/v1/health` | Diagnostik Python, platform, torch/CUDA, Ultralytics, dan konstanta court |
| POST | `/api/v1/analysis/jobs` | Upload lalu proses di background; respons 202 berisi status job |
| GET | `/api/v1/analysis/jobs/{job_id}` | Status, progres, ETA, error, dan `result_url` satu job |
| GET | `/api/v1/analysis/jobs` | Daftar job sejak server terakhir berjalan |
| GET | `/api/v1/analysis/results` | Ringkasan hasil tersimpan, terbaru dulu |
| POST | `/api/v1/analysis/analyze` | Upload dan proses video; request menunggu sampai hasil tersedia |
| GET | `/api/v1/analysis/result/{video_id}` | Baca hasil dari cache atau JSON |
| GET | `/api/v1/analysis/sample` | Respons demonstrasi statis; bukan analisis input |
| POST | `/api/v1/live/calibrate` | Mengubah kalibrasi sesi live berdasarkan `session_id` |
| GET | `/api/v1/live/sessions` | Daftar metadata sesi aktif pada proses server tersebut |
| POST | `/api/v1/live/webrtc/offer` | Negosiasi SDP |
| WebSocket | `/api/v1/live/ws` | JPEG biner, pesan kontrol, dan telemetry |

Dokumentasi interaktif default: `/docs`, `/redoc`; schema OpenAPI: `/openapi.json`. Belum ada autentikasi/otorisasi pada endpoint di atas. Belum ada retry/pembatalan job, unduh video overlay, hapus hasil, atau RTSP. Detail endpoint upload untuk frontend: [video-api.md](video-api.md).

## Upload video

Content type: `multipart/form-data`.

| Field | Wajib | Bentuk |
| --- | --- | --- |
| `file` | Ya | File dengan ekstensi `.mp4`, `.mov`, `.avi`, `.mkv`, atau `.webm` |
| `calibration_corners` | Tidak | String JSON empat pasangan piksel `[[x,y], ...]` |
| `game_mode` | Tidak | `singles` (default `VIDEO_GAME_MODE`) atau `doubles`; menentukan garis samping IN/OUT |

Ukuran file maksimum `MAX_UPLOAD_MB` (default 500 MB). Tanpa `calibration_corners`, server mencoba deteksi court otomatis dari beberapa frame; bila gagal, dipakai perspektif perkiraan dengan peringatan di `pipeline.warnings`.

Urutan sudut: jauh-kiri, jauh-kanan, dekat-kanan, dekat-kiri. Tidak ada parameter FPS atau pilihan model pada endpoint ini. Pojok yang dikirim selalu pojok **tunggal**, termasuk pada `game_mode=doubles`; garis ganda dihitung dari geometri lapangan. Contoh string kalibrasi hanya menunjukkan format, bukan kalibrasi universal:

```json
[[360,300],[920,300],[1120,610],[160,610]]
```

Contoh PowerShell, ganti path video dengan file yang tersedia:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/v1/analysis/jobs -F "file=@C:/videos/rally.mp4"
```

`POST /jobs` langsung mengembalikan 202. Client memantau `GET /jobs/{job_id}` sampai status `done` (hasil di `result_url`) atau `failed` (alasan di `error`). `POST /analyze` menunggu seluruh video selesai, yang di CPU dapat memakan waktu jauh lebih lama dari durasi video. Ekstensi yang ditolak, `calibration_corners` yang bukan JSON empat titik, dan `game_mode` selain `singles`/`doubles` menghasilkan 400; file di atas batas ukuran menghasilkan 413. Error pemrosesan menjadi 500 pada `/analyze` dan status `failed` pada job. Validasi Pydantic/FastAPI dapat menghasilkan 422. Status job disimpan di SQLite `JOB_STORE_PATH`; jika status tidak ada tetapi JSON hasil ditemukan, endpoint status mengembalikan job `done`. Job aktif dengan heartbeat kedaluwarsa dijadwalkan ulang jika file upload masih tersedia. Persistent disk tetap diperlukan agar database, upload, dan hasil bertahan saat deploy/restart.

## Struktur hasil video

Sumber: [schemas/analysis.py](../app/schemas/analysis.py).

| Model | Field |
| --- | --- |
| `Point2D` | `x`, `y` sebagai float; satuan ditentukan field induk |
| `TrajectoryPoint` | `frame_idx`, `timestamp`, `pixel`, `court` opsional, `confidence` |
| `BounceEvent` | `bounce_index`, `frame_idx`, `timestamp`, `pixel_coord`, `court_coord`, `speed_kmh`, `is_in`, `distance_to_line_cm`, `hit_frame_idx` |
| `AnalysisSummary` | `total_shots`, `total_bounces`, `in_count`, `out_count`, `in_percentage`, `max_speed_kmh`, `avg_speed_kmh` |
| `VideoAnalysisResponse` | `video_id`, `filename`, `fps`, `total_frames`, `duration_seconds`, `bounces`, `summary`, `trajectory_sample`, `pipeline` |
| `AnalysisJobStatus` | `job_id`, `status`, `filename`, `created_at`, `started_at`, `finished_at`, `frames_done`, `total_frames`, `progress`, `eta_seconds`, `queue_position`, `error`, `result_url` |
| `AnalysisListItem` | `video_id`, `filename`, `original_filename`, `created_at`, `duration_seconds`, `total_bounces`, `in_count`, `out_count`, `in_percentage`, `max_speed_kmh`, `detector`, `calibration`, `game_mode` |

Semantik yang perlu diperhatikan:

- `filename` adalah nama file upload yang sudah diubah menjadi UUID. Nama asli ada di `pipeline.original_filename`. `job_id` sama dengan `video_id`.
- Timestamp upload dinyatakan dalam detik relatif video dengan resolusi satu frame (`pipeline.timestamp_resolution_s`); gunakan `frame_idx` untuk mencocokkan ke video. Koordinat piksel dan court tidak mempunyai satuan yang sama; court memakai meter.
- `trajectory_sample` hanya berisi frame yang bolanya terdeteksi, diambil merata sepanjang video hingga `VIDEO_TRAJECTORY_SAMPLE_MAX` titik (default 300). Frame tanpa deteksi tidak diisi tebakan.
- `speed_kmh`, `max_speed_kmh`, dan `avg_speed_kmh` dapat `null` bila tidak dapat dihitung. Pada upload dengan `pipeline.speed_method` = `avg_hit_to_bounce`, `speed_kmh` adalah kecepatan rata-rata dari kaki pemain yang memukul ke titik pantulan (bukan kecepatan lepas raket), dan `hit_frame_idx` adalah frame pukulan yang dipakai. Alasan nilai yang dibuang tercatat di `pipeline.speed`. Definisi dan evaluasi: [laporan 04](../tasks/report/04-evaluasi-kecepatan-pukulan-ke-pantulan.md).
- `total_shots` upload saat ini `null`: deteksi pukulan dipakai untuk kecepatan, tetapi belum cukup akurat untuk dihitung jumlahnya.
- Bila kalibrasi lapangan tidak valid (`pipeline.calibration` = `default_perspective`, `pipeline.court_reliable` = `false`), `bounces[].court_coord`, `is_in`, `distance_to_line_cm`, `speed_kmh`, `trajectory_sample[].court`, serta `summary.in_count`, `out_count`, `in_percentage`, `max_speed_kmh`, dan `avg_speed_kmh` bernilai `null`. Client menampilkannya sebagai "tidak diketahui", bukan OUT atau 0. Jumlah pantulan dan posisi piksel tetap tersedia.
- `pipeline.game_mode` mencatat garis samping yang dipakai IN/OUT (`singles` atau `doubles`). Servis belum dibedakan: pada `doubles`, bola servis yang jatuh di lorong ganda tetap dihitung IN.
- `pipeline` mencatat detector, backend, metode bounce, kalibrasi, peringatan, dan waktu proses per tahap (`timings_s`). `fps` adalah frame rate video sumber; kecepatan proses ada di `pipeline.processing_fps`.
- `total_shots` saat ini disamakan dengan `total_bounces`. Jangan menafsirkannya sebagai hitungan pukulan yang sudah dideteksi terpisah.
- Kecepatan ringkasan berasal dari daftar event bounce, bukan maksimum/rata-rata seluruh frame.
- `is_in` hanya boolean. Tidak ada confidence keputusan atau nilai unknown. Definisi `distance_to_line_cm` dan model radius masih perlu validasi terhadap kebutuhan kontak nyata.
- Model `ShotMetric` didefinisikan tetapi tidak menjadi field pada respons video saat ini.

GET hasil mengembalikan schema yang sama; jika tidak ditemukan, respons 404. `/sample` selalu memakai data contoh yang sudah ditulis di kode.

## Kalibrasi live dan WebSocket

Body `POST /api/v1/live/calibrate`:

```json
{
  "session_id": "id-dari-event-session_started",
  "corners": [
    {"x": 360, "y": 300},
    {"x": 920, "y": 300},
    {"x": 1120, "y": 610},
    {"x": 160, "y": 610}
  ]
}
```

Jika jumlah titik bukan empat, handler mengembalikan `{"success":false,"error":"Exactly 4 corners are required."}` dengan status HTTP default 200. ID sesi yang tidak aktif/tidak dikenal menghasilkan 404. Jumlah empat belum menjamin geometri valid; validasi homografi ditangani pada B03.

WebSocket menerima JPEG sebagai pesan biner. Pesan teks `ping` dibalas `pong`. Kontrol kalibrasi menggunakan bentuk berikut:

```json
{"action":"calibrate","corners":[{"x":360,"y":300},{"x":920,"y":300},{"x":1120,"y":610},{"x":160,"y":610}]}
```

Setelah koneksi terbuka, server lebih dahulu mengirim `{"event":"session_started","session_id":"..."}`. Client memakai ID tersebut pada kontrol HTTP. Kontrol kalibrasi via WebSocket berlaku untuk koneksi itu saja.

Respons frame mengikuti `LiveFrameTelemetry` dengan tambahan `session_id`. Daftar lintasan dibatasi 20 titik dan frame counter dimulai dari satu untuk tiap sesi. Waktu adalah epoch detik dari server. `current_speed_kmh` dihitung pada event bounce dan nol pada frame biasa; bukan kecepatan kontinu. Data JPEG belum membawa timestamp capture. Pesan kontrol yang gagal diparse masih dapat diabaikan tanpa respons error.

`SessionInfo` berisi `session_id`, `created_at`, `is_active`, `calibrated`, `total_frames_processed`, dan `total_bounces_detected`. State pipeline/tracker, counter, lintasan, dan kalibrasi terpisah per sesi. Disconnect, 60 detik tanpa pesan, serta shutdown membersihkan state aktif. Timeout menutup WebSocket dengan kode 1001. Batas 60 detik saat ini konstan pada server.

## WebRTC

Offer: JSON `{"sdp":"...","type":"offer"}`. Jika aiortc tersedia, respons berisi `sdp` dan `type` answer. Jika tidak tersedia, manager mengembalikan objek `error` dengan status HTTP default. Koneksi yang dinegosiasikan belum mempunyai consumer track yang meneruskan frame ke analisis.

## Perubahan kontrak yang direncanakan

Job asynchronous upload sudah tersedia tanpa retry/pembatalan. Upload menerima mode tunggal/ganda; pembedaan servis/rally belum ada. Identitas kalibrasi live, mode permainan live, timestamp capture, kualitas estimasi, dan status keputusan unknown adalah kebutuhan rancangan berikutnya. Bentuk field/endpoint final belum diputuskan. Perubahan perlu dijalankan bersama integrasi frontend dan pengujian kontrak, bukan hanya mengganti contoh dalam dokumen ini.
