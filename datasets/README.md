# Tennis Vision — Inventaris Dataset

Pemeriksaan terakhir: **3 Desember 2026 (Asia/Jakarta)**. Persiapan data ini belum menjalankan training atau menghubungkan model baru ke aplikasi.

Inventaris lengkap, sumber, versi, lisensi yang dinyatakan sumber, dan kendala akses tersimpan di [dataset_inventory.json](dataset_inventory.json). Status unduhan Mendeley tersedia di [landing_points/download_inventory.json](landing_points/download_inventory.json).

**Checkpoint berhenti atas permintaan pengguna:** Straight Shot indoor dan outdoor sudah lengkap (234 video + 2 CSV, semua SHA-256 cocok). Secara keseluruhan, 436 dari 476 file Mendeley telah terverifikasi. Tersisa 40 video Outdoor Cross-court Shot. Downloader sudah berhenti; lanjutkan nanti dengan perintah unduhan penuh di bawah. Script, dokumentasi, dan metadata siap di-commit; dataset mentah tetap lokal dan diabaikan oleh Git.

| Dataset | Status | Pemeriksaan / kegunaan |
| --- | --- | --- |
| TrackNet Tennis | Arsip tersedia; CRC lolos | 19.835 gambar cocok dengan 19.835 baris anotasi pada 95 CSV |
| Tennis Court Keypoints | Arsip tersedia; CRC lolos | 8.841 gambar cocok dengan anotasi 14 keypoint; 6.630 train dan 2.211 validation |
| Tennis Ball Detection — Roboflow v1 | Menunggu akses akun | Ekspor YOLOv8; sumber menampilkan 5.743 gambar dan lisensi CC BY 4.0 |
| Tennis Shot Side-View and Top-View — Mendeley v4 | Lihat laporan unduhan | 472 video berpasangan dan 4 CSV; verifikasi ukuran dan SHA-256 sumber untuk setiap file |
| OpenSportsLab Tennis Localization | Menunggu akses akun | Gated; data pada branch `swing-data`, format Parquet + WebDataset, lisensi sumber AGPL-3.0 |
| InOrOut | Tautan sumber belum dapat diakses | Kedua ID Google Drive mengembalikan 404 tanpa autentikasi; lisensi belum dinyatakan di README sumber |

Laporan pemeriksaan dua arsip yang sudah ada: [existing_dataset_audit.json](existing_dataset_audit.json). CRC dan konsistensi struktur tidak membuktikan ketepatan anotasi secara visual.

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
- Timestamp kontak, sinkronisasi video, ketepatan anotasi, dan kesesuaian sudut kamera HP tetap perlu divalidasi.
- Nama CSV sumber `Outdoot Field - Crosscourt Shot.csv` sengaja dipertahankan apa adanya.

---

## 1. TrackNet (Tennis Ball Tracking & Trajectory)
- **Status:** ✅ **Repository & Pretrained Model Terpasang**
- **Direktori:** `datasets/tracknet/`
- **Arsip lokal:** `datasets/tracknet/Dataset.zip`; belum diekstrak untuk training.
- **File Model:** `models/tracknet.pt` (42.8 MB) & `datasets/tracknet/tracknet_weights.pt`
- **Arsitektur:** Menggunakan 3 frame berurutan untuk menghasilkan *heatmap* probabilitas posisi bola tenis berkecepatan tinggi.
- **Sumber arsip frame dan anotasi (19.835 labeled frames):**
  Tersedia di Google Drive resmi penulis:
  `https://drive.google.com/drive/folders/11r0RUaQHX7I3ANkaYG4jOxXK1OYo01Ut`

---

## 2. Tennis Court Keypoints (Gholamreza)
- **Status:** ✅ **Arsip sudah tersedia dan lolos CRC** (7.255.696.316 byte)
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
  - **Opsi B (CLI):** Masukkan API key gratis Anda ke `download_roboflow.py` lalu jalankan script.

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
