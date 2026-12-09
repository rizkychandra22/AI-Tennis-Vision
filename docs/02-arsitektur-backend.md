# Arsitektur backend

Snapshot kode: **3 Desember 2026**. [Indeks](README.md) · [Task stabilisasi](../tasks/02-stabilisasi-backend.md).

## Arsitektur saat ini

Backend adalah satu aplikasi Python/FastAPI. REST menerima video dan membaca hasil; WebSocket menerima frame JPEG. Tidak ada antrean pekerjaan, database, atau worker inferensi terpisah yang diimplementasikan.

```mermaid
flowchart TD
    Client[Client HTTP atau WebSocket] --> API[FastAPI dan router]
    API --> Upload[VideoService: proses seluruh video]
    API --> Live[LiveService global]
    Upload --> Modules[Tracker, court, bounce, speed, classifier]
    Live --> Pipeline[VisionPipeline]
    Pipeline --> Modules
    Upload --> Store[AnalysisService]
    Store --> Cache[Cache dalam proses]
    Store --> JSON[File JSON hasil]
    Live --> Telemetry[Telemetry per frame]
    API --> RTC[WebRTCManager: negosiasi SDP]
```

`VideoService` merangkai modul vision sendiri; ia **tidak memanggil `VisionPipeline`**. `VisionPipeline` dipakai oleh `LiveService`. Dua jalur ini sudah memiliki perilaku berbeda, termasuk rentang angka kecepatan fallback dan dasar timestamp.

## Pembagian tanggung jawab

### Pembagian tim dan batas integrasi

Arahan pengguna pada **4 Desember 2026** membagi pengerjaan menjadi dua jalur:

| Jalur | Penanggung jawab | Bagian utama |
| --- | --- | --- |
| Video rekaman/upload | Prima Pratama | `app/api/analysis.py`, `app/services/video_service.py`, `app/services/job_service.py`, alur upload/pemrosesan/hasil |
| Live streaming saat permainan berlangsung | Rizky Chandra | `app/api/live.py`, `app/services/live_service.py`, `app/streaming/`, integrasi kamera dan telemetry live |
| Integrasi bersama | Prima Pratama dan Rizky Chandra | `app/vision/`, schema hasil, konfigurasi/model/dataset, router aplikasi, dan penyimpanan hasil yang digunakan kedua jalur |

`app/vision/pipeline.py` saat ini digunakan jalur live; modul vision di dalamnya juga digunakan jalur video. Perbaikan modul bersama perlu memperhitungkan kedua pemanggil. Pipeline bersama pada diagram target berarti berbagi implementasi; state tracker, lintasan, kalibrasi, dan timestamp harus tetap terpisah untuk setiap video atau sesi live.

Batas integrasi yang perlu disepakati adalah format frame dan timestamp beserta satuannya, identitas sumber/sesi, versi kalibrasi/model, bentuk event kontak/IN-OUT/kecepatan, serta representasi hasil yang belum tersedia. Pemrosesan upload harus tidak menghambat penerimaan frame live. Detail kontrak tersebut masih pekerjaan implementasi, bukan API baru yang sudah aktif.

Fokus pengembangan bersama asisten mengikuti jalur live. Pembagian ini tidak menetapkan WebRTC/RTSP sebagai transport final dan belum menetapkan apakah video live harus disimpan sebagai file rekaman. Alur live yang sudah menerima frame saat ini adalah WebSocket JPEG; WebRTC baru signaling.

### Pemetaan modul saat ini

| Lokasi | Tanggung jawab sekarang |
| --- | --- |
| [app/main.py](../app/main.py) | Membuat aplikasi, CORS, direktori runtime, dan memasang router |
| [app/core/config.py](../app/core/config.py) | Settings dari environment dan `.env` |
| [app/api/router.py](../app/api/router.py) | Prefix `/api/v1`, health, router analysis/live |
| [app/api/analysis.py](../app/api/analysis.py) | Upload, hasil berdasarkan ID, dan contoh respons |
| [app/api/live.py](../app/api/live.py) | Kalibrasi, daftar sesi, WebRTC offer, WebSocket |
| [app/services/video_service.py](../app/services/video_service.py) | Decode video, kalibrasi court, deteksi bola TrackNet/YOLO, bounce CatBoost/heuristik, ringkasan, metadata `pipeline`, penyimpanan |
| [app/services/job_service.py](../app/services/job_service.py) | Job upload di background (`ThreadPoolExecutor`), status, progres, ETA |
| [app/services/live_service.py](../app/services/live_service.py) | Decode JPEG, frame counter, trajectory terbaru, telemetry |
| [app/services/analysis_service.py](../app/services/analysis_service.py) | Cache hasil, baca/tulis JSON atomik, validasi ID, daftar hasil |
| [app/vision/tracknet_detector.py](../app/vision/tracknet_detector.py), [bounce_catboost.py](../app/vision/bounce_catboost.py), [court_detector.py](../app/vision/court_detector.py) | Model jalur upload: TrackNet (torch/OpenVINO), CatBoost bounce, deteksi 14 keypoint court |
| [app/vision/pipeline.py](../app/vision/pipeline.py) | Orkestrasi analisis frame live |
| [app/streaming/session_manager.py](../app/streaming/session_manager.py) | Metadata sesi dalam memori |
| [app/streaming/webrtc.py](../app/streaming/webrtc.py) | Peer connection dan negosiasi SDP; belum membaca track video |
| [app/schemas/analysis.py](../app/schemas/analysis.py), [live.py](../app/schemas/live.py) | Bentuk data Pydantic |

## Modul vision

| Modul | Mekanisme aktif | Batas saat ini |
| --- | --- | --- |
| [BallDetector](../app/vision/ball_detector.py) | YOLO kelas COCO 32; pilih confidence tertinggi; fallback kontur HSV | Filter kelas masih tetap 32, belum disesuaikan untuk model bola kelas tunggal |
| [BallTracker](../app/vision/ball_tracker.py) | `deque`, posisi deteksi dan extrapolation kecepatan konstan | Prediksi dimasukkan kembali sehingga dapat berlanjut tanpa batas kehilangan yang dimaksud |
| [BounceDetector](../app/vision/bounce_detector.py) | Puncak lokal koordinat y pada jendela lima titik | Kandidat perubahan lintasan belum membuktikan kontak dengan lantai |
| [CourtModel](../app/vision/court.py) | Homografi empat sudut atau perspektif perkiraan dari dimensi frame | Tidak mendeteksi garis otomatis; hasil homografi gagal belum ditolak dengan benar |
| [SpeedEstimator](../app/vision/speed_estimator.py) | Jarak dua titik pada bidang dibagi interval frame/FPS; cap 280 km/jam | Belum menggunakan timestamp capture untuk live atau merekonstruksi gerak 3D |
| [InOutClassifier](../app/vision/in_out_classifier.py) | Batas persegi panjang dan radius yang dikonfigurasi | Default tunggal; upload memakai `game_mode` (tunggal/ganda), live tetap tunggal; area servis belum ada |

## Penyimpanan dan lifecycle

- Upload disimpan sebagai `data/uploads/<uuid>.<ext>`. UUID file upload dipakai sebagai `job_id` dan `video_id` hasil. Nama asli upload ada di `pipeline.original_filename`. File upload dihapus setelah job selesai/gagal kecuali `KEEP_UPLOADS=true`.
- Hasil video disimpan di `data/results/<video_id>.json` dan cache proses. JSON dapat dibaca ulang jika penulisannya berhasil.
- Status job upload disimpan pada SQLite `JOB_STORE_PATH` (default `data/jobs.sqlite3`) agar bisa dibaca proses API lain pada instance yang sama dan dipulihkan setelah restart. Job selesai dipulihkan dari JSON hasil; job aktif dengan heartbeat kedaluwarsa dijadwalkan ulang jika upload masih ada. Ketiga lokasi data harus berada pada persistent disk. SQLite lokal bukan storage bersama untuk beberapa mesin; horizontal scaling membutuhkan database dan queue eksternal.
- JSON hasil ditulis atomik (file sementara lalu `os.replace`). Kegagalan simpan diteruskan sehingga job menjadi `failed`. Daftar hasil dibaca dari isi `RESULTS_DIR`; kebijakan retensi belum tersedia.
- Sesi live dan peer connection disimpan dalam memori proses. `close_session` menandai sesi tidak aktif; bukan menghapus seluruh state.
- `LiveService` adalah singleton pengelola registry, tetapi setiap koneksi memiliki `LiveStreamState` dan `VisionPipeline` sendiri. State aktif dibuang saat disconnect, idle 60 detik, atau shutdown. Model detector saat ini dibuat bersama pipeline sesi; biaya memori dan throughput beberapa pipeline perlu diukur pada V02/V03.
- Inisialisasi service/pipeline terjadi melalui import modul dan dapat memuat YOLO. Saat bobot lokal tidak ditemukan, library dapat mencoba mengambil model default.
- Menambah worker server tidak otomatis menyelesaikan masalah: cache, sesi, kalibrasi, dan peer connection tetap terpisah antar proses dan tidak memiliki koordinasi bersama.

## Arsitektur target — usulan, belum tersedia

```mermaid
flowchart LR
    API[Validasi API] --> Job[Pengelola pekerjaan video]
    Job --> Worker[Worker inferensi]
    Worker --> Shared[Pipeline analisis bersama]
    Session[State terpisah per sesi live] --> Shared
    Shared --> Quality[Evaluasi kualitas dan ketidakpastian]
    Quality --> Results[Penyimpanan hasil dan metadata]
    Results --> Client[Status dan hasil ke client]
```

Pisahkan pekerjaan video yang panjang dari event loop, satukan logika inti upload/live, dan buat state temporal per sumber. Pemilihan teknologi antrean/database masih terbuka; diagram ini tidak berarti Redis, Celery, atau database tertentu sudah digunakan.

Target berikutnya adalah identitas analisis yang konsisten, status pekerjaan, versi model/kalibrasi, penanganan resource saat gagal, dan hasil tidak tersedia ketika bukti tidak cukup. Pelaksanaannya tercatat dalam B01–B08, M01–M06, dan I01–I05.
