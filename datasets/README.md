# Tennis Vision — Inventaris Dataset

Pemeriksaan terakhir: **4 Desember 2026 (Asia/Jakarta)**. Persiapan data ini belum menjalankan training atau menghubungkan model baru ke aplikasi.

Inventaris lengkap, sumber, versi, lisensi yang dinyatakan sumber, dan kendala akses tersimpan di [dataset_inventory.json](dataset_inventory.json). Status unduhan Mendeley tersedia di [landing_points/download_inventory.json](landing_points/download_inventory.json).

**Status akhir:** Mendeley versi 4 sudah lengkap: **472 video + 4 CSV**, total **2.601.104.000 byte**. Ukuran dan SHA-256 seluruh 476 file cocok dengan metadata sumber; tidak ada file tersisa atau error unduhan. Downloader telah selesai. Roboflow, OpenSportsLab, dan InOrOut ditunda sesuai permintaan pengguna. Script, dokumentasi, dan metadata siap di-commit; dataset mentah tetap lokal dan diabaikan oleh Git.

| Dataset | Status | Pemeriksaan / kegunaan |
| --- | --- | --- |
| TrackNet Tennis | Diekstrak, CRC/decode lolos, manifest tersedia | 19.835 gambar; satu label dikecualikan; 19.642 jendela tiga frame |
| Tennis Court Keypoints | Diekstrak, CRC/decode lolos, split sumber diperbaiki | 8.841 gambar; split lokal 6.307 train / 1.201 validation / 1.333 test |
| Tennis Ball Detection — Roboflow v1 | Menunggu akses akun | Ekspor YOLOv8; sumber menampilkan 5.743 gambar dan lisensi CC BY 4.0 |
| Tennis Shot Side-View and Top-View — Mendeley v4 | Lengkap; seluruh SHA-256 lolos | 472 video berpasangan dan 4 CSV, total 2.601.104.000 byte |
| OpenSportsLab Tennis Localization | Menunggu akses akun | Gated; data pada branch `swing-data`, format Parquet + WebDataset, lisensi sumber AGPL-3.0 |
| InOrOut | Tautan sumber belum dapat diakses | Kedua ID Google Drive mengembalikan 404 tanpa autentikasi; lisensi belum dinyatakan di README sumber |

Laporan pemeriksaan dua arsip yang sudah ada: [existing_dataset_audit.json](existing_dataset_audit.json). CRC dan konsistensi struktur tidak membuktikan ketepatan anotasi secara visual.

## Ekstraksi dan persiapan eksperimen

Kedua ZIP dataset yang ditemukan di proyek sudah diekstrak; arsip asli tetap disimpan:

- TrackNet → `datasets/tracknet/raw_data/Dataset/` (19.931 file: gambar, CSV, dan Readme).
- Court Keypoints → `datasets/court_keypoints/raw_data/data/` (8.843 file: gambar dan JSON).

Seluruh **28.676 gambar** berhasil didecode. Satu koordinat TrackNet berada di luar indeks gambar dan dikecualikan dari eksperimen; 230 gambar court memiliki keypoint di luar bingkai yang tetap dipertahankan serta ditandai. Seluruh **472 video / 55.284 frame** Mendeley berhasil didecode. Ada **78 pasangan view** dengan jumlah frame/durasi berbeda yang memerlukan pemeriksaan sinkronisasi.

Manifest, split berdasarkan sumber, loader, aturan normalisasi, dan perintah untuk membuat ulang tersedia pada [prepared/README.md](prepared/README.md). Laporan mesin tersimpan pada `prepared/`; atribusi pada [ATTRIBUTION.md](ATTRIBUTION.md). Raw data, JSONL besar, dan preview lokal diabaikan Git.

## Mendeley: unduh dan periksa

[Sumber versi 4](https://data.mendeley.com/datasets/75m8vz7jr2/4), DOI `10.17632/75m8vz7jr2.4`, lisensi sumber **CC BY 4.0**.

Jalankan dari root `Tennis-Vision` dengan Python 3.11+ pada Windows:

```powershell
python -B AI-Tennis-Vision/datasets/landing_points/download_mendeley.py --workers 8
```

File disimpan di `datasets/landing_points/raw_data/`, mengikuti hierarki sumber. File parsial memakai ekstensi `.part`; pengulangan perintah melanjutkan transfer dan melewati file yang sudah lolos SHA-256. Penguncian proses mencegah dua downloader berjalan bersamaan. Script tidak membutuhkan token maupun paket tambahan.

Untuk hanya menyelesaikan Straight Shot indoor dan outdoor lalu berhenti otomatis:

```powershell
python -B AI-Tennis-Vision/datasets/landing_points/download_mendeley.py --workers 16 --shots straight
```

Pilihan ini mencakup 234 video dan 2 CSV. Pada laporan, `selected_scope_complete` menjelaskan kelengkapan pilihan tersebut; `dataset_verified_files` dan `pending_files` menjelaskan kondisi seluruh dataset. Status seluruh dataset tetap `partial` apabila kelompok lain belum lengkap. Jalankan kembali perintah tanpa `--shots straight` untuk melanjutkan sisanya; file yang valid tidak diunduh ulang.

Verifikasi ulang tanpa jaringan:

```powershell
python -B AI-Tennis-Vision/datasets/landing_points/download_mendeley.py --verify-only
```

Metadata sumber tersedia di `landing_points/source_manifest.json`; laporan jumlah dan checksum tersedia di `landing_points/download_inventory.json`. Status `downloaded_verified` berarti seluruh file cocok dengan ukuran dan SHA-256 sumber, bukan bahwa akurasi anotasi sudah tervalidasi.

### Anotasi Mendeley

[Audit anotasi](landing_points/annotation_audit.json) menemukan 236 baris koordinat dengan pasangan indeks side-view/top-view yang cocok pada manifest sumber. Kolomnya adalah indeks pukulan, jarak ke garis samping **ganda** terdekat, dan jarak ke baseline dalam meter.

- Koordinat berupa jarak terhadap garis, bukan koordinat piksel kontak atau XY dengan titik nol di tengah lapangan.
- Hanya **5 dari 236** baris memiliki jarak negatif; dataset ini bukan benchmark IN/OUT yang seimbang.
- Kedua sudut pandang dari pukulan yang sama harus tetap berada pada split yang sama saat eksperimen.
- Timestamp kontak, sinkronisasi/identitas pasangan video, ketepatan anotasi, dan kesesuaian sudut kamera HP tetap perlu divalidasi; 78 pasangan berbeda jumlah frame/durasi.
- Nama CSV sumber `Outdoot Field - Crosscourt Shot.csv` sengaja dipertahankan apa adanya.

---

## 1. TrackNet (Tennis Ball Tracking & Trajectory)
- **Status:** Kode referensi, bobot, hasil ekstraksi, dan manifest lokal tersedia; belum terintegrasi ke runtime.
- **Direktori:** `datasets/tracknet/`
- **Arsip lokal:** `datasets/tracknet/Dataset.zip`; diekstrak ke `datasets/tracknet/raw_data/` dengan pemeriksaan CRC. Panduan manifest dan loader: [prepared/README.md](prepared/README.md).
- **File Model:** `models/tracknet.pt` (42.8 MB) & `datasets/tracknet/tracknet_weights.pt`
- **Arsitektur:** Menggunakan 3 frame berurutan untuk menghasilkan *heatmap* probabilitas posisi bola tenis berkecepatan tinggi.
- **Sumber arsip frame dan anotasi (19.835 labeled frames):**
  Tersedia di Google Drive resmi penulis:
  `https://drive.google.com/drive/folders/11r0RUaQHX7I3ANkaYG4jOxXK1OYo01Ut`

---

## 2. Tennis Court Keypoints (Gholamreza)
- **Status:** Arsip sudah diekstrak; CRC dan decode seluruh gambar lolos (arsip 7.255.696.316 byte).
- **Sumber:** Hugging Face (`Gholamreza/tennis_court_keypoints_dataset`)
- **Direktori:** `datasets/court_keypoints/`
- **Fungsi:** Titik-titik sudut lapangan tenis untuk kalibrasi kamera dan homografi otomatis.
- **Cara Unduh:**
  Jalankan script di dalam foldernya:
  ```powershell
  python datasets/court_keypoints/download_court_dataset.py
  ```

---

## 3. Tennis Ball Detection (Roboflow Universe)
- **Status:** 🔑 **Membutuhkan API Key Gratis Roboflow / Download Langsung via Browser**
- **Sumber:** `https://universe.roboflow.com/teniss/tennis-ball-detection-rujjm-31q69`
- **Direktori:** `datasets/roboflow_ball_detection/`
- **Jumlah Data:** 5.743 gambar berlabel *tennis ball*.
- **Cara Unduh:**
  - **Opsi A (Browser - Direkomendasikan):** Buka link di browser, klik tombol **"Download Dataset"**, pilih format **YOLOv8**, lalu ekstrak zip ke folder `datasets/roboflow_ball_detection/`.
  - **Opsi B (CLI, ditunda):** Siapkan `ROBOFLOW_API_KEY` melalui environment lokal ketika pekerjaan ini dilanjutkan. Jangan menyimpan key dalam kode/Git; periksa pembacaan environment pada downloader sebelum menjalankannya.

---

## 4. OpenSportsLab Bounce & Action Localization (OSL-loc-tennis-public)
- **Status:** 🔒 **Gated Dataset di Hugging Face (Perlu Login Akun HF)**
- **Sumber:** `https://huggingface.co/datasets/OpenSportsLab/OSL-loc-tennis-public`
- **Direktori:** `datasets/osl_bounce_localization/`
- **Fungsi:** Anotasi kejadian pantulan bola (*bounce events*) dan aksi pertandingan.
- **Cara Unduh:**
  1. Kunjungi halaman dataset di Hugging Face: `https://huggingface.co/datasets/OpenSportsLab/OSL-loc-tennis-public`
  2. Klik tombol **"Agree and access repository"** (gratis).
  3. Setelah akun mendapat akses, gunakan `huggingface_hub.snapshot_download` dengan `repo_type="dataset"` dan `revision="swing-data"`; catat commit yang diunduh. Script `download_osl.py` lama masih memakai `load_dataset` pada revision default dan perlu disesuaikan sebelum dipakai untuk mengunduh paket video ini.

## InOrOut

[Repository sumber](https://github.com/SamPusegaonkar/InOrOut) memberikan dua tautan Google Drive untuk kelas IN dan OUT. Pada pemeriksaan 3 Desember 2026, kedua ID mengembalikan HTTP 404 tanpa autentikasi. Status ini belum membedakan file privat dari file yang sudah dihapus. Belum ada data InOrOut yang berhasil diunduh, dan README sumber tidak menyebutkan lisensi dataset. Diperlukan tautan resmi yang dapat diakses serta kejelasan ketentuan penggunaan sebelum training.
