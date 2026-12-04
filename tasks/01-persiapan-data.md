# 01 — Persiapan dan pemeriksaan data

[Indeks tasks](README.md) · [Dokumen dataset](../docs/04-dataset-dan-model.md). Status: **sebagian selesai**. Tanggal: **4 Desember 2026**.

## D01 — Inventaris dan provenance

Prioritas: P1. Status: **selesai untuk inventaris saat ini**. Dependensi: sumber dan file lokal.

- [x] Catat enam dataset, lokasi, kegunaan, versi yang diketahui, dan kendala akses.
- [x] Bedakan status unduhan dari kesiapan training.
- [x] Catat deklarasi lisensi sumber dan ketidakjelasan yang masih tersisa.
- [x] Simpan status dataset yang ditunda sesuai instruksi pengguna.

Kriteria selesai: semua kandidat mempunyai entri yang tidak mengklaim validasi melebihi bukti. Bukti: [inventaris](../datasets/dataset_inventory.json). Kejelasan hak/atribusi yang belum tuntas tetap menjadi pekerjaan D06.

## D02 — Integritas TrackNet dan Court Keypoints

Prioritas: P1. Status: **selesai untuk integritas arsip dan struktur anotasi**. Dependensi: D01.

- [x] Verifikasi CRC kedua ZIP.
- [x] Cocokkan 19.835 gambar TrackNet dengan 19.835 baris pada 95 CSV.
- [x] Catat 729 frame `visibility=0` dengan koordinat kosong sesuai schema sumber.
- [x] Cocokkan 8.841 gambar court dengan 6.630 record train dan 2.211 validation, masing-masing 14 keypoint.
- [x] Periksa duplikasi ID dan perpotongan ID split court.

Kriteria selesai: tidak ada kerusakan CRC atau pasangan file yang hilang pada audit. Bukti: [existing_dataset_audit.json](../datasets/existing_dataset_audit.json). Pemeriksaan ini tidak mencakup akurasi label secara visual atau kebocoran antar pertandingan.

## D03 — Lengkapi Mendeley v4

Prioritas: P1. Status: **selesai untuk unduhan dan audit struktur**. Dependensi: D01.

- [x] Unduh 472 MP4 + 4 CSV dengan struktur sumber dipertahankan.
- [x] Cocokkan ukuran dan SHA-256 seluruh 476 file; total 2.601.104.000 byte.
- [x] Cocokkan indeks 236 anotasi dengan dua pandangan video pada manifest.
- [x] Catat lima baris dengan jarak negatif serta konvensi jarak terhadap garis ganda/baseline.
- [x] Simpan downloader yang mendukung resume, mode verifikasi, dan penguncian proses.

Kriteria selesai: `downloaded_verified`, `pending_files=[]`, `errors=[]`. Bukti: [laporan unduhan](../datasets/landing_points/download_inventory.json), [audit anotasi](../datasets/landing_points/annotation_audit.json).

## D04 — Siapkan data eksperimen tanpa mengubah sumber

Prioritas: P1. Status: **persiapan otomatis selesai; validasi semantik/kontak masih terbuka**. Dependensi: D02, D03.

- [x] Ekstrak arsip ke area data lokal yang diabaikan Git dan catat hubungan serta SHA-256 arsip sumber.
- [x] Audit decoding seluruh 28.676 gambar dan 472 video / 55.284 frame; tandai satu anotasi TrackNet di luar indeks gambar serta 230 gambar court dengan keypoint di luar bingkai.
- [x] Tinjau contoh visual TrackNet/Court; pisahkan pemeriksaan sampel dari klaim ketepatan seluruh label.
- [x] Petakan arti visibility/status TrackNet, urutan 14 keypoint, serta konvensi Mendeley.
- [x] Buat manifest split per game TrackNet dan per ID video Court, gabungkan pasangan video Court yang sama berdasarkan review, dan pertahankan pasangan side/top Mendeley dalam satu record test.
- [x] Periksa FPS, PTS, jumlah frame, hash piksel, dan kandidat dHash lintas split; catat 78 pasangan Mendeley dengan metadata waktu berbeda.
- [ ] Verifikasi identitas pukulan, sinkronisasi dan waktu kontak Mendeley secara visual; kesamaan metadata saja belum cukup.
- [ ] Perluas pengelompokan pertandingan/kamera Court serta review kemiripan di luar kandidat dHash yang sudah diperiksa sebelum mengklaim benchmark kamera/pertandingan baru.
- [x] Simpan preprocessing/normalisasi sebagai transformasi yang dapat diulang beserta seed dan versi.

Kriteria selesai: loader membaca split yang terdokumentasi, label memiliki semantik jelas, dan laporan mencatat kehilangan file, kegagalan decode, serta risiko leakage. Download lengkap tidak otomatis memenuhi task ini.

Bukti persiapan: [panduan dan laporan](../datasets/prepared/README.md), [konfigurasi](../datasets/preparation_config.json), serta delapan regression test pada `tests/test_dataset_preparation.py`. TrackNet menyediakan 19.642 jendela tiga frame. Satu label `game8/Clip2/94` memiliki y=720 pada gambar 1280×720 dan dikecualikan tanpa mengubah CSV asli. Dataset ini belum menjadi benchmark tujuh fitur aplikasi.

## D05 — Kumpulkan data validasi kamera HP dan kecepatan

Prioritas: P1. Status: **belum selesai**. Dependensi: kesepakatan perangkat/skenario pada V01.

- [ ] Tentukan sudut kamera, resolusi/FPS, pencahayaan, dan variasi lapangan yang akan diuji.
- [ ] Rekam klip uji terpisah dari data pengembangan, termasuk bola hilang, occlusion, dan kontak dekat garis.
- [ ] Anotasi waktu kontak serta posisi jatuh dengan metode pemeriksaan ulang yang terdokumentasi.
- [ ] Siapkan referensi kecepatan yang terukur dan selaraskan waktunya dengan video.

Kriteria selesai: dataset uji deployment memiliki sumber, ground truth, dan batas pengukuran yang jelas. Tidak menetapkan jumlah sampel/akurasi final sebelum disepakati.

## D06 — Tuntaskan ketentuan penggunaan dan kualitas data

Prioritas: P1. Status: **sebagian; deklarasi dan atribusi sumber dicatat, ketentuan upstream masih terbuka**. Dependensi: D01, D04.

- [x] Pisahkan lisensi yang dinyatakan sumber dari ketentuan yang belum dikonfirmasi.
- [ ] Pastikan ketentuan dataset/bobot yang akan dipakai, terutama TrackNet dan sumber asli court.
- [x] Siapkan catatan atribusi sumber serta perubahan turunan lokal; lengkapi saat ketentuan upstream diperoleh. Bukti: [ATTRIBUTION.md](../datasets/ATTRIBUTION.md).
- [x] Tetapkan subset kandidat eksperimen/evaluasi serta batas klaim: TrackNet/Court untuk baseline dengan pengecualian label, Mendeley test-only dengan 5 jarak negatif dan tanpa ground truth kontak/kecepatan. Kelayakan benchmark final tetap mengikuti validasi D04/D05.

Kriteria selesai: setiap dataset/model yang dipilih mempunyai catatan penggunaan dan kualitas yang dapat ditinjau; jangan menandai sumber yang belum jelas sebagai sudah disetujui.

## D07 — Dataset tambahan

Prioritas: sesuai kebutuhan eksperimen. Status: **ditunda atas permintaan pengguna**. Dependensi: instruksi lanjutan dan akses sumber.

- [ ] Roboflow: siapkan akses akun, ekspor v1 YOLOv8, periksa class mapping dan pasangan image/label.
- [ ] OpenSportsLab: dapatkan akses yang sah, sesuaikan downloader ke `swing-data`, catat commit dan shard yang diunduh.
- [ ] InOrOut: peroleh tautan sumber yang bisa diakses dan ketentuan dataset, kemudian audit label/duplikasi.

Kriteria selesai: tiap sumber yang akhirnya dipilih terunduh serta lolos pemeriksaan format/integritas. Ketiadaan ketiga dataset ini tidak menghentikan audit data yang sudah tersedia.
