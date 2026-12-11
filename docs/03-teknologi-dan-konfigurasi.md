# Teknologi dan konfigurasi

Snapshot: **3 Desember 2026**. [Indeks](README.md) · [requirements.txt](../requirements.txt).

## Stack backend

Angka berikut adalah batas versi yang dideklarasikan, **bukan hasil lockfile atau daftar versi yang pasti terpasang**.

| Komponen | Deklarasi | Penggunaan |
| --- | --- | --- |
| Python | Versi backend belum dikunci | Bahasa backend; helper Mendeley memakai fitur Python 3.11+ dan penguncian Windows |
| FastAPI | `>=0.110.0` | REST, WebSocket, validasi request, OpenAPI |
| Uvicorn | `[standard]>=0.29.0` | Server ASGI |
| python-multipart | `>=0.0.9` | Upload multipart |
| Pydantic | `>=2.7.0` | Schema dan serialisasi respons |
| pydantic-settings | `>=2.2.0` | Membaca konfigurasi environment/`.env` |
| NumPy | `>=1.24.0,<2.0.0` | Koordinat, matriks, perhitungan numerik |
| OpenCV headless | `>=4.9.0.80` | Decode video/JPEG, HSV, kontur, homografi |
| Ultralytics | `>=8.2.0` | Memuat dan menjalankan YOLO |
| SciPy | `>=1.12.0` | Dideklarasikan; dipakai juga pada kode eksperimen TrackNet, tidak terlihat sebagai komponen inti runtime `app/` |
| websockets | `>=12.0` | Dependency transport; endpoint aplikasi memakai API WebSocket FastAPI |
| aiofiles / aiohttp | `>=23.2.1` / `>=3.9.3` | Dideklarasikan; belum digunakan untuk membuat jalur upload menjadi nonblocking |
| aiortc / av | `>=1.8.0` / `>=12.0.0` | Fondasi WebRTC; implementasi sekarang terbatas pada signaling |

PyTorch diperlukan oleh YOLO/TrackNet tetapi tidak dipin langsung di requirements backend. `/health` mencoba membaca versi torch dan ketersediaan CUDA; informasi tersebut tidak merupakan hasil benchmark inferensi.

Frontend berada di repository saudara `App-Tennis-Vision`, memakai React, TypeScript, Vite, React Router, Tailwind CSS, dan komponen UI. Frontend merupakan konsumen backend, bukan bagian server FastAPI.

## Model dan eksperimen

| Aset | Status |
| --- | --- |
| `models/yolov8n.pt` | Fallback detector bola jika TrackNet tidak tersedia; output confidence bukan probabilitas bounce |
| `models/tracknet.pt` | Detector bola yang dipakai bersama adapter upload dan live (`VIDEO_DETECTOR=tracknet`) |
| `models/ctb_bounce_split_train.cbm` | CatBoost bounce train-only; default lokal, threshold 0,35 dipilih pada validation |
| `models/ctb_regr_bounce.cbm` | Model pretrained fallback; evaluasi uji berisiko bocor karena data game ikut training |
| `models/court_model.pt` | Deteksi 14 keypoint court untuk kalibrasi otomatis upload (TennisCourtDetector pretrained) |
| `models/tracknet_ov_*.xml/.bin` | Dibuat lokal untuk backend OpenVINO (FP32 otomatis, INT8 lewat `tools/bench_tracknet.py`) |

Bobot runtime lama sudah dilacak di repository; artifact train-only yang baru dibuat belum masuk staging. Model tersebut dibuat dengan `tools/train_bounce_catboost.py` dari `datasets/tracknet/Dataset.zip`; SHA-256 dan metrik run ada di [laporan model](../tasks/report/05-model-analisis-bersama.md). Sertakan artifact `ctb_bounce_split_train.cbm` bersama perubahan runtime agar checkout lain dapat memakai model default. Dataset sumber tidak perlu di-commit. Bila model train-only tidak tersedia, engine mencoba model pretrained fallback dengan threshold 0,45 lalu heuristik repo, dan mencatat pilihan tersebut di `pipeline.warnings`.

Kode eksperimen ada di [datasets/tracknet](../datasets/tracknet/README.md). Requirements repository tersebut memuat pin lama seperti torch 1.5.0 dan NumPy 1.19.5, berbeda dari environment backend. Script bounce juga mengimpor pandas, scikit-learn, CatBoost, dan tqdm. Jangan menganggap semua dependency eksperimen sudah tercakup oleh requirements backend; kompatibilitasnya masuk task M01.

Model yang tersedia bukan bukti bahwa fine-tuning, evaluasi, atau integrasi selesai. Label kelas model juga perlu diverifikasi sebelum mengganti bobot: filter tetap `classes=[32]` tidak cocok begitu saja untuk model satu kelas berindeks 0.

### Persiapan dataset lokal

Pipeline persiapan terpisah dari runtime aplikasi: `datasets/prepare_available.py` mengekstrak dan mengaudit data, `datasets/prepared_loader.py` membaca manifest, dan `datasets/check_prepared.py` memeriksa split serta mencoba loader aktual. Tidak ada training atau perubahan endpoint dari proses ini.

Environment audit 4 Desember 2026 memakai Python 3.11.18, NumPy 1.26.4, OpenCV 4.11.0, PyAV 18.1.1, dan Pillow 13.0.0. Dependency audit dicatat pada [requirements-preparation.txt](../datasets/requirements-preparation.txt); ini bukan lockfile seluruh backend. Seed split, pemetaan label, dan normalisasi ada pada [preparation_config.json](../datasets/preparation_config.json). Perintah dan batas pemakaian tersedia di [panduan data](../datasets/prepared/README.md).

## Konfigurasi aplikasi

Sumber: [Settings](../app/core/config.py). Path default bersifat relatif terhadap working directory, sehingga jalankan server dari root `AI-Tennis-Vision`.

| Variabel | Default | Arti |
| --- | --- | --- |
| `APP_NAME` | `Tennis Vision API` | Nama aplikasi |
| `APP_VERSION` | `1.0.0` | Versi metadata aplikasi; bukan penanda kesiapan produksi |
| `DEBUG` | `True` | Field boolean settings; tidak otomatis mengubah parameter debug FastAPI di kode saat ini |
| `HOST` | `127.0.0.1` | Alamat bind server saat dijalankan dengan `python -m app.main` |
| `PORT` | `8080` | Port server saat dijalankan dengan `python -m app.main` |
| `API_STR` | `/api/v1` | Prefix endpoint fitur |
| `UPLOAD_DIR` | `data/uploads` | File input |
| `RESULTS_DIR` | `data/results` | JSON hasil |
| `JOB_STORE_PATH` | `data/jobs.sqlite3` | Registry status job upload; arahkan ke persistent disk production |
| `JOB_STALE_AFTER_SECONDS` | `180` | Heartbeat tanpa progres sebelum job `processing` dipulihkan setelah worker mati |
| `MODELS_DIR` | `models` | Bobot model lokal |
| `YOLO_MODEL_NAME` | `yolov8n.pt` | Nama bobot default |
| `BALL_CONF_THRESHOLD` | `0.35` | Threshold YOLO |
| `TRACKER_BUFFER_SIZE` | `30` | Kapasitas riwayat tracker |
| `VIDEO_DETECTOR` | `tracknet` | Detector bola upload: `tracknet` atau `yolo` |
| `VIDEO_BOUNCE` | `catboost` | Metode pantulan yang dipakai upload dan live: `catboost` atau `repo` (heuristik y) |
| `TRACKNET_WEIGHTS` / `CATBOOST_BOUNCE_MODEL` / `COURT_WEIGHTS` | `models/tracknet.pt` / `models/ctb_bounce_split_train.cbm` / `models/court_model.pt` | Path bobot model |
| `CATBOOST_BOUNCE_THRESHOLD` | `0.35` | Ambang model bounce train-only; dipilih dari split validation |
| `CATBOOST_BOUNCE_FALLBACK_MODEL` / `CATBOOST_BOUNCE_FALLBACK_THRESHOLD` | `models/ctb_regr_bounce.cbm` / `0.45` | Bobot dan ambang fallback pretrained |
| `TORCH_DEVICE` | `auto` | `auto`, `cpu`, atau `cuda` untuk TrackNet/court |
| `TRACKNET_BACKEND` | `torch` | `torch`, `openvino` (≈1,8× lebih cepat di CPU uji, hasil identik), atau `openvino_int8` (≈5×, butuh `nncf`) |
| `TRACKNET_INT8_MODEL` / `OPENVINO_PRECISION` | `models/tracknet_ov_int8.xml` / `f32` | Model INT8 dan presisi OpenVINO |
| `VIDEO_TRAJECTORY_SAMPLE_MAX` | `300` | Maksimum titik `trajectory_sample` |
| `VIDEO_SPEED_MIN_KMH` / `VIDEO_SPEED_MAX_KMH` | `5.0` / `260.0` | Kecepatan upload di luar rentang ini menjadi `null` |
| `VIDEO_SPEED_METHOD` | `avg_hit_to_bounce` | `avg_hit_to_bounce` (rata-rata dari kaki pemukul ke pantulan) atau `instant_pre_bounce` (metode lama) |
| `VIDEO_HIT_MODEL` / `VIDEO_HIT_THRESHOLD` | `models/ctb_hit_split_train.cbm` / `0.15` | Model CatBoost pukulan; bila file tidak ada, upload memakai metode lama dengan peringatan |
| `VIDEO_HIT_MIN_FLIGHT_S` / `VIDEO_HIT_MAX_FLIGHT_S` | `0.25` / `2.5` | Waktu terbang pukulan ke pantulan yang diterima |
| `VIDEO_PERSON_CONF` / `VIDEO_PERSON_IMGSZ` | `0.3` / `640` | Deteksi orang (YOLO COCO) pada frame pukulan; 1280 tidak menambah cakupan di split uji |
| `VIDEO_COURT_AUTO` | `True` | Deteksi court otomatis bila `calibration_corners` tidak dikirim |
| `VIDEO_COURT_SAMPLES` / `VIDEO_COURT_MAX_JITTER_PX` / `VIDEO_COURT_REFINE` | `5` / `15.0` / `True` | Jumlah frame sampel, batas pergeseran pojok antar frame, dan refine garis |
| `VIDEO_GAME_MODE` | `singles` | Garis samping IN/OUT upload bila field `game_mode` tidak dikirim: `singles` atau `doubles` |
| `MAX_UPLOAD_MB` | `500` | Upload lebih besar ditolak dengan 413 |
| `KEEP_UPLOADS` | `False` | `False` = file upload dihapus setelah job selesai/gagal |
| `VIDEO_JOB_WORKERS` | `1` | Jumlah video yang diproses bersamaan |
| `CORS_ORIGINS` | localhost, 127.0.0.1, string subdomain Vercel, dan `*` | Konfigurasi masih permisif; belum kebijakan deployment final |

`.env` dibaca sebagai UTF-8 dan field tambahan diabaikan. Environment proses dapat menimpa `.env`. Gunakan boolean seperti `true`/`false` untuk `DEBUG`; nilai `release` pernah menyebabkan validasi settings gagal. Jangan menyimpan token atau isi `.env` dalam dokumentasi/commit.

Untuk satu instance backend di production, arahkan `UPLOAD_DIR`, `RESULTS_DIR`, dan `JOB_STORE_PATH` ke persistent disk yang sama. Jika direktori tersebut ephemeral, deploy/restart tetap dapat menghapus upload, JSON hasil, dan registry SQLite. Registry SQLite lokal ini tidak ditujukan untuk beberapa instance backend dengan disk terpisah; deployment horizontal/serverless memerlukan database dan queue bersama.

### Profil deployment Railway dengan memori terbatas

Backend membatasi thread pool OpenMP/MKL/OpenBLAS ke 2 secara default sebelum model dimuat. Nilai dapat ditimpa melalui environment. Untuk Railway, buat Volume dengan mount path `/app/data`, lalu set `UPLOAD_DIR=/app/data/uploads`, `RESULTS_DIR=/app/data/results`, dan `JOB_STORE_PATH=/app/data/jobs.sqlite3`. Jalankan satu replica karena registry job memakai SQLite lokal. Pertahankan `KEEP_UPLOADS=false` agar video sumber dibuang setelah job selesai; JSON hasil dan status job tetap tersimpan pada Volume. Jika memori masih mendekati batas, set `VIDEO_PERSON_IMGSZ=480` di Railway (default lokal tetap `640`; ukuran yang lebih rendah dapat mengurangi deteksi pemain dan membuat estimasi kecepatan tidak tersedia). `VIDEO_JOB_WORKERS` sudah default `1`.

String `https://*.vercel.app` pada daftar origin tidak merupakan konfigurasi regex. Kebijakan origin dan credentials perlu ditetapkan secara eksplisit pada task B06.

## Konvensi geometri dan waktu

Berikut adalah **nilai dan konvensi kode saat ini**, bukan sertifikasi terhadap standar pertandingan.

| Parameter | Nilai |
| --- | --- |
| Panjang lapangan | 23,77 m |
| Lebar tunggal / ganda | 8,23 m / 10,97 m |
| Jarak service line dari net | 6,40 m |
| Tinggi net tengah | 0,914 m; belum menjadi rekonstruksi tinggi bola |
| Radius bola | 0,033 m |

Piksel memakai x ke kanan dan y ke bawah. Koordinat court berpusat pada net: x mengikuti panjang lapangan, y mengikuti lebar. Homografi sekarang memetakan empat sudut **tunggal** ke x ±11,885 m dan y ±4,115 m. Urutannya: jauh-kiri, jauh-kanan, dekat-kanan, dekat-kiri.

Upload menggunakan timestamp relatif video `frame_idx / fps`. Live menggunakan waktu monotonic relatif sesi; kedua adapter mengirim timestamp aktual frame ke engine bersama.

Speed bersama memakai rata-rata jarak kaki pemain pemukul ke titik bounce pada bidang court dibagi waktu terbang. Metode ini membutuhkan kalibrasi valid, deteksi pukulan, dan pemain yang cocok. Metode `instant_pre_bounce` tetap tersedia sebagai fallback dengan kualitas lebih rendah. IN/OUT juga memerlukan kalibrasi valid; hasil tetap `null` bila sudut court tidak dapat dipercaya. Nilai speed ini bukan kecepatan lepas raket atau lintasan 3D bola di udara.
