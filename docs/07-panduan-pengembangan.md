# Panduan pengembangan

[Indeks](README.md) · [Daftar tugas](../tasks/README.md).

## Menjalankan backend lokal

Jalankan dari root **`AI-Tennis-Vision`**, bukan root repository frontend atau parent `Tennis-Vision`. Direktori upload, hasil, model, dan `.env` sekarang bergantung pada working directory.

Gunakan virtual environment yang sudah disiapkan. Jika belum ada, buat environment terpisah dengan versi Python yang akan diuji terhadap requirements; versi runtime backend belum dikunci. Script unduhan Mendeley memerlukan Python 3.11+ pada Windows.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DEBUG = 'false'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Perintah install di atas adalah langkah setup, bukan bukti dependency sudah kompatibel. Jangan memasang requirements lama TrackNet ke environment backend tanpa mengevaluasi konflik versinya. `.env` tidak perlu disalin ke dokumentasi; contoh nama variabel tersedia pada [dokumen konfigurasi](03-teknologi-dan-konfigurasi.md).

`DEBUG=release` pada environment pernah menyebabkan import Settings gagal. Override boolean yang valid jika kondisi itu terjadi. Mengimpor aplikasi juga dapat memuat YOLO; pastikan bobot lokal dan resource tersedia. Tidak perlu menyalakan server hanya untuk memeriksa tautan Markdown atau metadata dataset.

Setelah server berjalan, buka `http://127.0.0.1:8000/docs`. Gunakan `/api/v1/health` untuk diagnostik dependency dan `/api/v1/analysis/sample` untuk contoh schema. Keberhasilan endpoint contoh tidak membuktikan inferensi bekerja.

## Dataset

Mendeley sudah lengkap. Verifikasi offline dari root `AI-Tennis-Vision`:

```powershell
python -B datasets/landing_points/download_mendeley.py --verify-only
```

Untuk melanjutkan unduhan yang terputus pada masa mendatang, gunakan script yang sama tanpa `--verify-only`. Ia memeriksa checksum file yang sudah ada, melanjutkan `.part`, dan mengunci proses agar tidak berjalan ganda. Laporan unduhan diperbarui ketika dijalankan; perbarui juga ringkasan dokumentasi bila status berubah.

TrackNet dan Court Keypoints masih berupa arsip. Ekstraksi serta pembentukan struktur training adalah task D04. Jangan mengubah data asli saat melakukan normalisasi anotasi; hasil turunan harus mempunyai metadata asal.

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
