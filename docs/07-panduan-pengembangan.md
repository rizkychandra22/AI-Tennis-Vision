# Panduan pengembangan

[Indeks](README.md) · [Daftar tugas](../tasks/README.md).

## Alur branch tim

`development` adalah tempat integrasi bersama **Prima Pratama (video)** dan **Rizky Chandra (live streaming)**. Branch induk live `feat/live-stream` dibuat dari `development` untuk ketentuan umum dan integrasi fitur live. Setiap fitur spesifik live dibuat dari induk tersebut. Hasil integrasi yang sudah diuji masuk ke `development`, lalu ke `main`.

```text
development → feat/live-stream (induk live)
                     ├─ feat/live-session-state → PR ke induk live
                     ├─ feat/live-frame-timing → PR ke induk live
                     └─ feat/live-model-integration → PR ke induk live
induk live → PR → development
development → feat/<nama-fitur-video> → PR → development
development → pengujian integrasi dan rilis → PR → main
```

Branch induk live dibuat pada 4 Desember 2026 dari commit `f1c0e6a` pada `development`. Lingkup branch induk saat ini adalah [ketentuan umum live](08-live-streaming.md), alur pengerjaan, dan batas integrasi. B04 dan fitur teknis lain dikerjakan pada branch turunan masing-masing. Nama branch fitur pada diagram adalah pola, bukan pernyataan bahwa semua branch sudah dibuat. Konfigurasi branch protection remote belum diperiksa atau diubah.

Untuk fitur live berikutnya, simpan dahulu perubahan induk dalam commit, lalu jalankan dari root backend saat working tree bersih:

```powershell
git switch feat/live-stream
git switch -c feat/<nama-fitur-live>
```

Ganti `<nama-fitur-live>` dengan nama konkret sebelum menjalankan perintah. Kerjakan satu lingkup yang dapat direview, jalankan pengujian sesuai perubahan, perbarui docs/tasks, lalu commit pada branch fitur. Saat siap berbagi, push branch tersebut dan buat PR dengan target **`feat/live-stream`**. Branch induk kemudian diajukan ke `development` setelah fitur live yang diperlukan lolos pemeriksaan. Branch fitur video Prima dapat dibuat dari `development` sesuai alur tim. Perubahan pada modul vision/schema bersama perlu menjelaskan dampaknya untuk kedua jalur dan ditinjau bersama.

Sebelum penggabungan, selaraskan branch turunan dengan induk dan selaraskan induk dengan perubahan terbaru `development`; ulangi pemeriksaan yang terdampak. Hindari force-push pada branch bersama. PR `development` ke `main` dilakukan setelah pengujian integrasi video dan live serta pemeriksaan rilis V04. Pembuatan branch fitur tidak melakukan merge, commit, atau push otomatis.

## Menjalankan backend lokal

Jalankan dari root **`AI-Tennis-Vision`**, bukan root repository frontend atau parent `Tennis-Vision`. Direktori upload, hasil, model, dan `.env` sekarang bergantung pada working directory.

Gunakan virtual environment yang sudah disiapkan. Jika belum ada, buat environment terpisah dengan versi Python yang akan diuji terhadap requirements; versi runtime backend belum dikunci. Script unduhan Mendeley memerlukan Python 3.11+ pada Windows.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.main
```

Perintah install di atas adalah langkah setup, bukan bukti dependency sudah kompatibel. Jangan memasang requirements lama TrackNet ke environment backend tanpa mengevaluasi konflik versinya. `.env` tidak perlu disalin ke dokumentasi; contoh nama variabel tersedia pada [dokumen konfigurasi](03-teknologi-dan-konfigurasi.md).

Atur `HOST` dan `PORT` di `.env` untuk mengubah alamat server, lalu jalankan ulang proses. Nilai awalnya `127.0.0.1` dan `8080`. `DEBUG` harus bernilai boolean yang valid; nilai `release` menyebabkan validasi Settings gagal. Mengimpor aplikasi juga dapat memuat YOLO; pastikan bobot lokal dan resource tersedia. Tidak perlu menyalakan server hanya untuk memeriksa tautan Markdown atau metadata dataset.

`python -m app.main` mengaktifkan Uvicorn auto-reload (`reload=True`): perubahan file `.py` saat server hidup memulai ulang worker. Auto-reload tidak menyalakan server yang berhenti, dan watcher standar tidak memantau `.env` atau bobot model; perubahan keduanya memerlukan restart manual. Bila memilih menjalankan Uvicorn langsung, pakai `uvicorn app.main:app --reload` untuk development. Jangan gunakan `--reload` di production.

Setelah server berjalan, buka alamat `http://<HOST>:<PORT>/docs` sesuai `.env`. Gunakan `/api/v1/health` untuk diagnostik dependency dan `/api/v1/analysis/sample` untuk contoh schema. Keberhasilan endpoint contoh tidak membuktikan inferensi bekerja.

## Dataset

Mendeley sudah lengkap. Verifikasi offline dari root `AI-Tennis-Vision`:

```powershell
python -B datasets/landing_points/download_mendeley.py --verify-only
```

Untuk melanjutkan unduhan yang terputus pada masa mendatang, gunakan script yang sama tanpa `--verify-only`. Ia memeriksa checksum file yang sudah ada, melanjutkan `.part`, dan mengunci proses agar tidak berjalan ganda. Laporan unduhan diperbarui ketika dijalankan; perbarui juga ringkasan dokumentasi bila status berubah.

TrackNet dan Court Keypoints sudah diekstrak; manifest, split, dan loader tersedia pada [panduan data eksperimen](../datasets/prepared/README.md). Persiapan teknis D04 telah selesai, sedangkan review lanjutan kontak/sinkronisasi dan pengelompokan kamera masih terbuka. Jangan mengubah data asli saat melakukan normalisasi anotasi; hasil turunan harus mempunyai metadata asal.

## Pemeriksaan sesuai jenis perubahan

| Perubahan | Pemeriksaan yang diperlukan |
| --- | --- |
| Dokumentasi | Tautan relatif, kesesuaian dengan kode, konsistensi status, dan `git diff --check` |
| Downloader/data | Ukuran/checksum, resume, laporan kegagalan, pasangan file/anotasi |
| Schema/API | Request valid/tidak valid, schema respons, error, dan dampak ke client |
| Tracking/bounce | Urutan sintetis terkontrol serta klip berlabel; deteksi hilang dan frame gap |
| Kalibrasi/IN-OUT | Titik valid/degenerat, transformasi, batas garis, mode permainan |
| Live/concurrency | Dua sesi, disconnect/reconnect, frame terlambat, resource cleanup |
| Model | Split evaluasi tetap, baseline, preprocessing, akurasi dan waktu inferensi |

Belum ada suite pengujian backend proyek yang dinyatakan lengkap. Reproduksi terarah pada review sebelumnya dan script referensi `datasets/tracknet/test.py` tidak sama dengan suite penerimaan seluruh aplikasi. Catat hasil uji yang benar-benar dijalankan pada task terkait.

## Git dan artefak

Commit kode, dokumen, dan metadata yang dapat direview. Dataset mentah, video, `.part`, bobot, virtual environment, dan secrets dikecualikan melalui [.gitignore](../.gitignore). Metadata boleh menjelaskan sumber/versi/checksum, tetapi jangan memasukkan token, URL privat bercredential, atau salinan `.env`.

`source_manifest.json` menjadi acuan file Mendeley; `download_inventory.json` menjadi bukti verifikasi terakhir. Perubahan status task harus menyertakan bukti, bukan hanya memindahkan checkbox.

## Cara melanjutkan pekerjaan

1. Baca [status task](../tasks/README.md) dan pilih item prioritas yang dependensinya tersedia.
2. Baca ketentuan dan kontrak terkait sebelum mengubah implementasi.
3. Lakukan perubahan dalam ruang lingkup task; pertahankan pembeda data demo dan hasil nyata.
4. Jalankan pemeriksaan yang relevan dan catat hasil/batasnya.
5. Perbarui task, kontrak API, dan dokumen perilaku yang berubah dalam perubahan yang sama.

Dataset Roboflow, OpenSportsLab, dan InOrOut tetap ditunda. Menyelesaikan dokumentasi ini tidak berarti training, integrasi model, atau perbaikan bug backend otomatis sudah dilakukan.
