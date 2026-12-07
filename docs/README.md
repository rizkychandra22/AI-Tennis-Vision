# Dokumentasi AI-Tennis-Vision

Diperbarui untuk dataset: **4 Desember 2026 — Asia/Jakarta**. Snapshot implementasi backend: 3 Desember 2026.

Backend ini bertujuan menganalisis bola tenis, lintasan, kontak dengan lapangan, kecepatan, dan keputusan IN/OUT. Implementasi sekarang masih prototipe. Dataset yang tersedia dan struktur kode belum membuktikan akurasi sistem atau kesiapan produksi.

## Peta dokumen

| Dokumen | Isi |
| --- | --- |
| [01 — Ketentuan proyek](01-ketentuan-proyek.md) | Tujuh fitur client, batas lingkup, ketentuan hasil, dan keputusan yang masih terbuka |
| [02 — Arsitektur backend](02-arsitektur-backend.md) | Komponen saat ini, penyimpanan, diagram dependensi, serta rancangan perbaikan |
| [03 — Teknologi dan konfigurasi](03-teknologi-dan-konfigurasi.md) | Library, model, konfigurasi, dan satuan data |
| [04 — Dataset dan model](04-dataset-dan-model.md) | Inventaris, anotasi, verifikasi, batas penggunaan, serta status model |
| [05 — Alur bisnis](05-alur-bisnis.md) | Alur upload, kalibrasi, analisis, hasil, dan live beserta jalur gagal |
| [06 — Kontrak API](06-kontrak-api.md) | Endpoint yang benar-benar tersedia dan perilakunya saat ini |
| [07 — Panduan pengembangan](07-panduan-pengembangan.md) | Menjalankan backend, pemeriksaan, penyimpanan artefak, dan pemeliharaan dokumentasi |
| [08 — Ketentuan umum live streaming](08-live-streaming.md) | Ruang lingkup jalur live, siklus sesi, branch turunan, dan tahapan pengujian model |
| [Daftar tugas](../tasks/README.md) | Progres berbentuk checklist, prioritas, dependensi, dan kriteria selesai |

## Cara membaca status

- **Saat ini:** berdasarkan kode atau artefak yang diperiksa, bukan janji bahwa fitur sudah diuji menyeluruh.
- **Target/usulan:** perilaku yang direncanakan; belum dianggap sebagai implementasi atau keputusan client.
- **Selesai:** ada bukti sesuai ruang lingkup item tersebut. Contohnya, checksum dataset lolos tidak berarti training selesai.
- **Ditunda:** sengaja belum dikerjakan sesuai instruksi pengguna atau menunggu akses/data.

## Sumber kebenaran

Kontrak aktif berada di [router](../app/api/router.py) dan [schema](../app/schemas/analysis.py). Konfigurasi default berada di [config.py](../app/core/config.py); nilai environment dapat menimpanya. Inventaris dataset berada di [dataset_inventory.json](../datasets/dataset_inventory.json), dengan bukti unduhan pada [laporan Mendeley](../datasets/landing_points/download_inventory.json) dan [audit arsip](../datasets/existing_dataset_audit.json).

Jika dokumen berbeda dari kode, catat perbedaan sebagai task dan perbarui dokumentasi. Rancangan masa depan dalam dokumen tidak mengubah API aktif.

## Ringkasan posisi proyek

| Area | Kondisi |
| --- | --- |
| Backend API dan modul vision | Kerangka tersedia; ada masalah akurasi data, validasi, dan konkurensi yang harus diperbaiki |
| TrackNet dan Court Keypoints | Diekstrak; seluruh gambar didecode; split, loader, dan review sampel tersedia; evaluasi bobot pretrained pada split uji TrackNet tersedia, belum ada training proyek |
| Mendeley v4 | Lengkap: 472 video + 4 CSV; checksum/decode lolos, 78 pasangan memerlukan review perbedaan durasi/jumlah frame |
| Roboflow, OpenSportsLab, InOrOut | Belum diunduh; ditunda sesuai permintaan pengguna |
| Model tambahan | TrackNet, CatBoost bounce, dan court detector terhubung ke jalur upload; live masih YOLO. Angka evaluasi belum bukti generalisasi ([laporan 02](../tasks/report/02-evaluasi-deteksi-bola-dan-pantulan.md)) |
| Frontend | Prototipe; tombol utama masih alert dan riwayat masih data contoh |
| Training dan evaluasi end-to-end | Belum dinyatakan selesai |

Urutan kerja yang diusulkan: perbaiki integritas hasil dan state backend, validasi data yang tersedia, evaluasi model, integrasikan frontend, lalu uji pada video kamera HP. Tiga dataset yang ditunda tidak otomatis menjadi prasyarat semua pekerjaan berikutnya.
