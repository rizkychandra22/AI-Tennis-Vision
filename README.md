# AI-Tennis-Vision

Backend analisis permainan tenis berbasis Python, FastAPI, dan computer vision. Proyek ini mengolah video untuk mendeteksi bola, melacak lintasan, mengenali kontak dengan lapangan, mengestimasi kecepatan, serta menentukan IN/OUT berdasarkan kalibrasi lapangan.

**Status: prototipe dalam pengembangan.** Kerangka API dan modul vision tersedia, tetapi integrasi model, validasi akurasi, dan alur aplikasi end-to-end belum selesai. Pembaruan dataset: **4 Desember 2026**; snapshot implementasi: **3 Desember 2026**.

[Dokumentasi](docs/README.md) · [Progres dan tugas](tasks/README.md) · [Inventaris dataset](datasets/README.md)

## Pembagian pengerjaan

Pembagian tim per 4 Desember 2026:

| Jalur | Penanggung jawab | Ruang lingkup |
| --- | --- | --- |
| Video rekaman/upload | Prima Pratama | Menerima file video, memproses rekaman, dan menyediakan hasil analisis |
| Live streaming permainan | Rizky Chandra | Menerima kamera saat permainan berlangsung, mengelola sesi/kalibrasi, dan mengirim hasil analisis live |

Fokus pengerjaan di workspace bersama asisten adalah jalur **live streaming**. Dataset, model, modul vision, dan kontrak hasil menjadi komponen integrasi bersama. Batas modul dan dependensinya dijelaskan pada [arsitektur backend](docs/02-arsitektur-backend.md); urutan pekerjaan live ada di [indeks tasks](tasks/README.md). Transport live final serta kebutuhan menyimpan rekaman sesi belum ditetapkan oleh pembagian ini.

Branch backend `feat/live-stream` saat ini menampung [ketentuan umum live](docs/08-live-streaming.md). Detail B04 dan fitur berikutnya dibuat pada branch turunan dari branch tersebut, lalu digabung kembali melalui PR. Setelah jalur live diuji, branch induk diajukan ke `development` untuk integrasi dengan video, kemudian `development` ke `main` setelah validasi.

## Fitur yang dituju

| Fitur | Tujuan |
| --- | --- |
| Ball Detection | Mendeteksi keberadaan dan posisi bola tenis |
| Ball Tracking | Melacak pergerakan dan lintasan antarframe |
| Ball Landing Detection | Menentukan waktu dan posisi kontak bola dengan lapangan |
| Speed Estimation | Mengestimasi kecepatan dalam km/jam dengan dasar pengukuran yang jelas |
| Court Detection | Mengenali garis, area, atau keypoint lapangan |
| Court Calibration | Memetakan koordinat kamera ke koordinat lapangan |
| IN/OUT Classification | Menentukan keputusan berdasarkan kontak dan batas area bermain |

Rincian lingkup dan keputusan yang masih terbuka ada pada [ketentuan proyek](docs/01-ketentuan-proyek.md).

## Teknologi utama

- **FastAPI, Uvicorn, Pydantic:** API, server, konfigurasi, dan schema data.
- **OpenCV dan NumPy:** pembacaan video, pemrosesan gambar, serta geometri lapangan.
- **Ultralytics/YOLO:** jalur deteksi bola yang tersedia saat ini.
- **WebSocket:** penerimaan frame JPEG dan pengiriman telemetry.
- **aiortc/PyAV:** fondasi WebRTC; implementasi saat ini baru menangani negosiasi koneksi.
- **File JSON dan cache proses:** penyimpanan hasil analisis saat ini.

Bobot TrackNet dan model bounce tersedia secara lokal, tetapi belum terintegrasi ke pipeline aplikasi. Versi dependency yang dideklarasikan ada di [requirements.txt](requirements.txt); penjelasan penggunaan dan konfigurasi ada di [dokumen teknologi](docs/03-teknologi-dan-konfigurasi.md).

## Struktur proyek

```text
AI-Tennis-Vision/
├── app/
│   ├── api/          # Endpoint REST dan WebSocket
│   ├── core/         # Konfigurasi aplikasi
│   ├── schemas/      # Model request/response
│   ├── services/     # Pemrosesan video, live, dan penyimpanan hasil
│   ├── streaming/    # Metadata sesi dan WebRTC
│   ├── vision/       # Deteksi, tracking, bounce, court, speed, IN/OUT
│   └── main.py       # Entry point FastAPI
├── data/             # Upload dan hasil runtime
├── datasets/         # Data lokal, downloader, manifest, dan laporan audit
├── models/           # Bobot model lokal
├── docs/             # Dokumentasi teknis dan alur bisnis
├── tasks/            # Checklist progres dan kriteria penerimaan
├── requirements.txt
└── README.md
```

Frontend berada pada proyek saudara `App-Tennis-Vision`. README ini membahas backend `AI-Tennis-Vision`.

## Menjalankan backend lokal

Jalankan perintah dari root **`AI-Tennis-Vision`**. Path konfigurasi, model, upload, dan hasil saat ini relatif terhadap working directory tersebut.

Jika belum ada virtual environment, buat terlebih dahulu:

```powershell
python -m venv .venv
```

Gunakan environment yang sudah ada jika proyek telah disiapkan. Instal dependency dan jalankan server:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.main
```

Versi Python backend belum dikunci; kompatibilitas dependency perlu diuji pada environment yang dipilih. Helper unduhan Mendeley memerlukan Python 3.11+ pada Windows. Requirements lama pada folder referensi TrackNet berbeda dari requirements backend.

Perintah `python -m app.main` menjalankan Uvicorn dengan auto-reload untuk perubahan file Python selama server masih berjalan. Mengubah `.env` atau file bobot model memerlukan restart manual. Mengedit file tidak menyalakan server yang sudah berhenti. Jika menjalankan lewat CLI Uvicorn, gunakan `uvicorn app.main:app --reload` untuk development; tanpa `--reload`, perubahan kode tidak memuat ulang proses.

Konfigurasi dibaca dari environment dan `.env` lokal, termasuk `HOST` dan `PORT` untuk alamat server. `DEBUG` harus bernilai boolean yang valid, bukan `release`. Pastikan bobot model tersedia; saat model lokal tidak ditemukan, library dapat mencoba mengunduh model default. Panduan lebih lengkap: [pengembangan lokal](docs/07-panduan-pengembangan.md).

Setelah server berjalan:

| Alamat | Fungsi |
| --- | --- |
| `http://127.0.0.1:8000/docs` | Dokumentasi API interaktif |
| `http://127.0.0.1:8000/redoc` | Referensi API |
| `http://127.0.0.1:8000/api/v1/health` | Diagnostik server dan dependency |
| `http://127.0.0.1:8000/api/v1/analysis/sample` | Contoh respons statis, bukan hasil inferensi |

## Alur analisis dan API

Upload saat ini diproses sampai selesai dalam request: simpan video → decode frame → deteksi/tracking → kandidat bounce → koordinat court, kecepatan, dan IN/OUT → ringkasan → simpan hasil JSON.

| Endpoint | Fungsi |
| --- | --- |
| `POST /api/v1/analysis/analyze` | Upload dan analisis video |
| `GET /api/v1/analysis/result/{video_id}` | Baca hasil analisis |
| `POST /api/v1/live/calibrate` | Kalibrasi live |
| `GET /api/v1/live/sessions` | Metadata sesi aktif |
| `WS /api/v1/live/ws` | Frame JPEG dan telemetry |
| `POST /api/v1/live/webrtc/offer` | Negosiasi WebRTC |

Lihat [kontrak API](docs/06-kontrak-api.md) untuk format input, respons, satuan, dan keterbatasannya. Diagram proses tersedia di [alur bisnis](docs/05-alur-bisnis.md).

## Status dataset

| Dataset | Status lokal |
| --- | --- |
| TrackNet Tennis | Diekstrak; 19.835 gambar, manifest dan split per game tersedia |
| Tennis Court Keypoints | Diekstrak; 8.841 gambar dengan 14 keypoint, split berdasarkan ID video sumber |
| Mendeley Tennis Shot v4 | Lengkap: 472 video + 4 CSV, total 2.601.104.000 byte; seluruh ukuran dan SHA-256 cocok |
| Tennis Ball Detection — Roboflow | Belum diunduh; ditunda |
| OpenSportsLab Tennis Localization | Belum diunduh; ditunda |
| InOrOut | Belum diunduh; ditunda |

Verifikasi unduhan tidak sama dengan validasi akurasi anotasi atau kesiapan training. Konvensi label, asal, deklarasi lisensi, dan batas penggunaan tercatat pada [dataset dan model](docs/04-dataset-dan-model.md) serta [inventaris JSON](datasets/dataset_inventory.json).

Persiapan dataset lokal menggunakan seed 42, menjaga pasangan view Mendeley tetap bersama, dan menyediakan loader TrackNet/Court. Panduan untuk membuat ulang serta laporan pemeriksaannya ada pada [datasets/prepared/README.md](datasets/prepared/README.md). Atribusi sumber dicatat di [datasets/ATTRIBUTION.md](datasets/ATTRIBUTION.md). Data ini belum melengkapi rekaman uji kamera HP, label kontak presisi, atau referensi kecepatan.

Verifikasi ulang Mendeley tanpa jaringan, dari root backend:

```powershell
python -B datasets/landing_points/download_mendeley.py --verify-only
```

## Fokus pengerjaan berikutnya

Masalah yang masih terbuka meliputi fallback kecepatan acak, prediksi tracker yang terlalu panjang, validasi homografi, state live global, serta pemrosesan video yang memblokir event loop. Deteksi court otomatis, integrasi TrackNet, dan integrasi frontend juga belum selesai. WebRTC belum memproses track video; ingest RTSP belum tersedia.

Prioritas, dependensi, bukti penyelesaian, dan kriteria penerimaan disimpan di [tasks/README.md](tasks/README.md). Kondisi aktual dan rancangan target dibedakan pada [arsitektur backend](docs/02-arsitektur-backend.md).

## Kontribusi dan penyimpanan artefak

Baca task terkait sebelum mengubah implementasi, jalankan pemeriksaan yang relevan, lalu perbarui dokumentasi dan checklist berdasarkan hasil yang benar-benar diperoleh. Dataset mentah, video, arsip, bobot, virtual environment, dan secrets diabaikan oleh [.gitignore](.gitignore). Simpan kode, dokumentasi, manifest, dan laporan yang dapat direview dalam Git.

Deklarasi lisensi masing-masing dataset dicatat terpisah dari kode proyek. README ini tidak menetapkan lisensi baru untuk proyek atau menyatakan seluruh ketentuan dataset sudah dituntaskan.
