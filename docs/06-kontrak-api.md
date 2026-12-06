# Kontrak API saat ini

Snapshot kode: **3 Desember 2026**. [Indeks](README.md). Ini mendokumentasikan perilaku aktif, bukan desain API target. Prefix fitur default adalah `/api/v1` dan bisa berubah melalui konfigurasi.

## Daftar endpoint

| Metode | Path default | Fungsi |
| --- | --- | --- |
| GET | `/` | Informasi aplikasi dan URL dokumentasi |
| GET | `/api/v1/health` | Diagnostik Python, platform, torch/CUDA, Ultralytics, dan konstanta court |
| POST | `/api/v1/analysis/analyze` | Upload dan proses video hingga hasil tersedia |
| GET | `/api/v1/analysis/result/{video_id}` | Baca hasil dari cache atau JSON |
| GET | `/api/v1/analysis/sample` | Respons demonstrasi statis; bukan analisis input |
| POST | `/api/v1/live/calibrate` | Mengubah kalibrasi sesi live berdasarkan `session_id` |
| GET | `/api/v1/live/sessions` | Daftar metadata sesi aktif pada proses server tersebut |
| POST | `/api/v1/live/webrtc/offer` | Negosiasi SDP |
| WebSocket | `/api/v1/live/ws` | JPEG biner, pesan kontrol, dan telemetry |

Dokumentasi interaktif default: `/docs`, `/redoc`; schema OpenAPI: `/openapi.json`. Belum ada autentikasi/otorisasi pada endpoint di atas. Belum ada endpoint job/status, daftar seluruh hasil, unduh video overlay, hapus hasil, atau RTSP.

## Upload video

Content type: `multipart/form-data`.

| Field | Wajib | Bentuk |
| --- | --- | --- |
| `file` | Ya | File dengan ekstensi `.mp4`, `.mov`, `.avi`, `.mkv`, atau `.webm` |
| `calibration_corners` | Tidak | String JSON empat pasangan piksel `[[x,y], ...]` |

Urutan sudut: jauh-kiri, jauh-kanan, dekat-kanan, dekat-kiri. Tidak ada parameter FPS, pilihan model, atau mode tunggal/ganda pada endpoint ini. Contoh string kalibrasi hanya menunjukkan format, bukan kalibrasi universal:

```json
[[360,300],[920,300],[1120,610],[160,610]]
```

Contoh PowerShell, ganti path video dengan file yang tersedia:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/v1/analysis/analyze -F "file=@C:/videos/rally.mp4"
```

Request menunggu pemrosesan seluruh video. Ekstensi yang ditolak menghasilkan 400; error pemrosesan di blok handler menjadi 500. Validasi Pydantic/FastAPI dapat menghasilkan 422. String kalibrasi yang gagal diparse belum menghasilkan error yang konsisten karena kode mengabaikannya.

## Struktur hasil video

Sumber: [schemas/analysis.py](../app/schemas/analysis.py).

| Model | Field |
| --- | --- |
| `Point2D` | `x`, `y` sebagai float; satuan ditentukan field induk |
| `TrajectoryPoint` | `frame_idx`, `timestamp`, `pixel`, `court` opsional, `confidence` |
| `BounceEvent` | `bounce_index`, `frame_idx`, `timestamp`, `pixel_coord`, `court_coord`, `speed_kmh`, `is_in`, `distance_to_line_cm` |
| `AnalysisSummary` | `total_shots`, `total_bounces`, `in_count`, `out_count`, `in_percentage`, `max_speed_kmh`, `avg_speed_kmh` |
| `VideoAnalysisResponse` | `video_id`, `filename`, `fps`, `total_frames`, `duration_seconds`, `bounces`, `summary`, `trajectory_sample` |

Semantik yang perlu diperhatikan:

- `filename` sekarang merupakan nama file upload yang sudah diubah menjadi UUID, bukan nama asli.
- Timestamp upload dinyatakan dalam detik relatif video. Koordinat piksel dan court tidak mempunyai satuan yang sama; court memakai meter.
- `trajectory_sample` diambil pada frame genap dan dipotong menjadi maksimal 100 titik pertama; bukan keseluruhan lintasan atau sampling merata sepanjang video.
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

Status job asynchronous, identitas kalibrasi, mode permainan, timestamp capture, kualitas estimasi, dan status keputusan unknown adalah kebutuhan rancangan berikutnya. Bentuk field/endpoint final belum diputuskan. Perubahan perlu dijalankan bersama integrasi frontend dan pengujian kontrak, bukan hanya mengganti contoh dalam dokumen ini.
