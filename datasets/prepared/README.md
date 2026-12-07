# Data lokal untuk eksperimen

Generator: [prepare_available.py](../prepare_available.py). Konfigurasi dan semantik label: [preparation_config.json](../preparation_config.json). Loader: [prepared_loader.py](../prepared_loader.py). Semua path pada manifest relatif terhadap root backend `AI-Tennis-Vision`.

Hasil terkini, jumlah split, pengecualian label, dan catatan review visual: [QUALITY_REVIEW.md](QUALITY_REVIEW.md).

## Membuat ulang

Jalankan dari root backend dengan arsip TrackNet/Court dan Mendeley yang telah diunduh:

```powershell
.\.venv\Scripts\python.exe -B datasets/prepare_available.py
.\.venv\Scripts\python.exe -B datasets/check_prepared.py
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_dataset_preparation.py -v
```

Dependency khusus audit tercatat pada [requirements-preparation.txt](../requirements-preparation.txt). Untuk environment baru, gunakan Python 3.11 dan instal file tersebut. Generator tidak mengunduh data atau melatih model. Ekstraksi membutuhkan ruang untuk salinan isi arsip dan cadangan 2 GiB; file yang sudah ada harus sesuai CRC sumber. Jika berbeda, proses berhenti tanpa menimpanya.

Pilihan `--stage extract`, `--stage images`, atau `--stage videos` menjalankan bagian terkait. Tahap `images` memerlukan hasil ekstraksi. JSONL dan gambar review dapat dibuat ulang dan diabaikan Git. JSON ringkasan, konfigurasi, kode, dan peta split disimpan dalam Git. `preparation_run.json` mencatat tahap terakhir, hash kode/konfigurasi, serta versi dependency; jalankan ulang seluruh tahap setelah mengubah konfigurasi.

Untuk menghitung ulang split setelah review kelompok video, gunakan `--stage images --reuse-image-audit`. Opsi ini memerlukan manifest sebelumnya, menghitung ulang SHA-256 setiap gambar, dan memakai hasil decode sebelumnya hanya jika byte file tetap sama. File yang berubah didecode ulang. Perubahan aturan decoding atau versi decoder memerlukan audit baru tanpa opsi ini.

## Split dan label

| Dataset | Unit pemisahan | Pemakaian |
| --- | --- | --- |
| TrackNet | `game1`–`game10`; semua klip satu game tetap bersama | Train/validation/test untuk baseline bola dan tracking |
| Court Keypoints | Awalan ID sebelum underscore terakhir, sebagai ID video sumber | Train/validation/test untuk baseline keypoint |
| Mendeley | Seluruh 236 pukulan disimpan pada test; dua view ada dalam satu record | Kandidat evaluasi jarak jatuh; bukan training klasifikasi IN/OUT |

Seed 42; proporsi 70/15/15 dihitung berdasarkan jumlah kelompok, dibulatkan dengan minimal satu kelompok per split, bukan berdasarkan jumlah gambar. Kelompok yang berbagi hash piksel identik digabung sebelum pembagian. Review kandidat dHash Court menemukan `8iUbr7o5v2w` dan `zVPe83ohIf4` menampilkan pertandingan/sudut kamera yang sama; keduanya juga digabung melalui `reviewed_group_links` pada konfigurasi. ID video berbeda tetap tidak membuktikan pertandingan atau kamera berbeda untuk seluruh dataset. Pemeriksaan dHash mendeteksi kandidat kemiripan, bukan membuktikan semua gambar berbeda.

TrackNet `visibility`: 0 di luar gambar, 1 jelas, 2 sulit dikenali, 3 terhalang. `status`: 0 terbang, 1 dipukul, 2 memantul. Koordinat bola blur mengacu ke posisi terakhir jejak menurut Readme sumber. Label 2 tetap kandidat bounce, belum ground truth waktu kontak presisi. Frame tanpa posisi memakai `null`, bukan `(0,0)`. Timestamp berasal dari indeks frame / 30 FPS dalam dokumentasi, bukan PTS kamera. Sumber menyebut 19.842 frame; isi arsip lokal yang diverifikasi berjumlah 19.835.

Court memiliki 14 titik dengan urutan pada konfigurasi. Sudut **single** berurutan keliling memakai indeks `[4,6,7,5]`, sudut **double** `[0,1,3,2]`; jangan memakai empat titik pertama untuk kalibrasi single. Keypoint di luar gambar dipertahankan, diberi penanda, dan tidak dijepit ke tepi gambar. Eksperimen heatmap perlu menentukan masking untuk titik tersebut.

Mendeley menyimpan jarak ke sideline **ganda** terdekat dan baseline dalam meter. Lima pukulan memiliki jarak negatif; ini belum benchmark IN/OUT seimbang. Tanpa orientasi lapangan, jarak tersebut belum bisa langsung menjadi XY aplikasi. Tidak tersedia label frame kontak atau kecepatan referensi. Kesamaan metadata waktu kedua view tidak membuktikan keduanya sinkron secara visual. Nama folder adalah sumber identitas view, karena sebagian prefix filename outdoor tidak konsisten.

## Loader dan hasil audit

```python
from datasets.prepared_loader import iter_samples, load_tracknet_window, load_court_sample

record = next(r for r in iter_samples('tracknet', 'train', eligible_only=True)
              if r['temporal_context'])
frames, target = load_tracknet_window(record)  # float32 [9,360,640], BGR
court = next(iter_samples('court_keypoints', 'validation', eligible_only=True))
image, keypoints = load_court_sample(court)    # [3,360,640], [14,2]
```

Urutan temporal: current, previous, previous_previous. Resize memakai interpolasi linear; piksel dibagi 255, koordinat diskalakan menurut dimensi asli. Jendela yang melintasi batas klip, gap, frame invalid, atau split berbeda ditolak. Tidak ada augmentasi acak dalam loader ini.

`eligible` hanya menandai kelayakan struktur/decode untuk penggunaan yang didokumentasikan. Ini bukan persetujuan lisensi, verifikasi seluruh label, atau hasil uji akurasi. Mendeley yang eligible tetap memerlukan label kontak dan sinkronisasi sebelum evaluasi multi-view.

- [extraction_report.json](extraction_report.json): asal, hash arsip, CRC hasil ekstraksi.
- [image_audit_summary.json](image_audit_summary.json): semua decode gambar, label invalid, split, duplikasi/kandidat kemiripan.
- [tracknet_splits.json](tracknet_splits.json) dan [court_keypoints_splits.json](court_keypoints_splits.json): pemetaan kelompok ke split.
- [video_audit_summary.json](video_audit_summary.json): decode setiap frame video, SHA-256, PTS, FPS, jumlah frame, dan pasangan view.
- [preparation_run.json](preparation_run.json): provenance proses.
- [validation_report.json](validation_report.json): pemeriksaan manifest aktual dan eksekusi loader pada setiap split.

Manifest lokal `tracknet.jsonl`, `court_keypoints.jsonl`, `mendeley.jsonl`, dan `video_audit.jsonl` memuat detail per sampel. Preview anotasi ada pada `.cache/`; pemeriksaan sampel visual tidak menggantikan audit seluruh label.
