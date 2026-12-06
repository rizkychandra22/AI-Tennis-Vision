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
| `models/yolov8n.pt` | Tersedia; nama model default runtime, deteksi menggunakan kelas 32 |
| `models/tracknet.pt` | Tersedia; belum dipakai `BallDetector` atau `BallTracker` runtime |
| `models/ctb_regr_bounce.cbm` | Tersedia; belum dipakai `BounceDetector` runtime |
| Court keypoint detector | Dataset tersedia; bobot detektor court belum tercatat dalam folder `models/` yang diperiksa |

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
| `API_V1_STR` | `/api/v1` | Prefix endpoint fitur |
| `UPLOAD_DIR` | `data/uploads` | File input |
| `RESULTS_DIR` | `data/results` | JSON hasil |
| `MODELS_DIR` | `models` | Bobot model lokal |
| `YOLO_MODEL_NAME` | `yolov8n.pt` | Nama bobot default |
| `BALL_CONF_THRESHOLD` | `0.20` | Threshold YOLO |
| `TRACKER_BUFFER_SIZE` | `30` | Kapasitas riwayat tracker |
| `CORS_ORIGINS` | localhost, 127.0.0.1, string subdomain Vercel, dan `*` | Konfigurasi masih permisif; belum kebijakan deployment final |

`.env` dibaca sebagai UTF-8 dan field tambahan diabaikan. Environment proses dapat menimpa `.env`. Gunakan boolean seperti `true`/`false` untuk `DEBUG`; nilai `release` pernah menyebabkan validasi settings gagal. Jangan menyimpan token atau isi `.env` dalam dokumentasi/commit.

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

Upload menggunakan timestamp relatif video `frame_idx / fps`. Live menggunakan waktu server `time.time()`, sementara estimasi kecepatannya masih mengasumsikan 30 FPS. Kedua arti timestamp ini belum diseragamkan.

Rumus aktif: `speed_kmh = distance_on_court_plane / (frame_interval / fps) * 3.6`, kemudian dibatasi maksimum 280. Besaran ini perlu dibedakan dari kecepatan ruang bola di udara. Perbaikan dasar waktu dan definisi metrik ada pada B05 dan M04.
