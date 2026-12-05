# 03 — Model dan pipeline analisis

[Indeks tasks](README.md) · [Ketentuan fitur](../docs/01-ketentuan-proyek.md). Status: **belum selesai**. Bobot tersedia tidak berarti model telah diintegrasikan atau divalidasi.

## M01 — Environment eksperimen dan baseline model

Prioritas: P1. Dependensi: D04, D06.

- [ ] Tetapkan environment eksperimen yang kompatibel dengan kode referensi dan backend tujuan.
- [ ] Catat asal/checksum bobot, arsitektur, input/output shape, normalisasi, dan versi dependency.
- [ ] Jalankan smoke test bobot YOLO, TrackNet, dan bounce yang dipilih pada input yang diketahui.
- [ ] Rekam baseline akurasi dan biaya inferensi sebelum fine-tuning.
- [ ] Putuskan cara memisahkan bobot asli dan hasil eksperimen tanpa merusak konfigurasi runtime.

Kriteria selesai: eksperimen bisa diulang dari manifest/config dan menghasilkan laporan baseline. Kegagalan memuat model dinyatakan jelas, bukan diam-diam dianggap keberhasilan fallback.

## M02 — Deteksi dan tracking bola (F01–F02)

Prioritas: P1. Dependensi: M01, B02, D04.

- [ ] Evaluasi YOLO umum terhadap TrackNet pada split yang sama dan kondisi bola kecil/blur/occlusion.
- [ ] Sesuaikan class mapping dengan bobot yang dipilih, bukan selalu kelas COCO 32.
- [ ] Integrasikan inferensi temporal TrackNet bila hasil eksperimen mendukung pemilihannya.
- [ ] Bedakan titik terdeteksi, terprediksi, dan hilang pada data lintasan.
- [ ] Rekam error lokalisasi, precision/recall, kontinuitas lintasan, dan waktu inferensi.

Kriteria selesai: model terpilih terhubung ke pipeline dan dievaluasi pada data yang tidak dipakai tuning. Fallback HSV tetap diberi identitas/kualitas tersendiri jika dipertahankan. Roboflow yang ditunda bukan alasan untuk mengklaim fine-tuning sudah dilakukan.

## M03 — Deteksi court dan kalibrasi (F05–F06)

Prioritas: P1. Dependensi: D04, M01, B03.

- [ ] Pastikan pemetaan urutan 14 keypoint dataset ke titik referensi lapangan.
- [ ] Siapkan/evaluasi model court; tentukan mekanisme koreksi manual saat deteksi kurang baik.
- [ ] Hubungkan deteksi ke homografi yang tervalidasi dan catat error pemetaan.
- [ ] Catat ukuran frame, mode lapangan, kualitas, dan identitas/versi kalibrasi.
- [ ] Uji perubahan resolusi, kamera bergeser, dan garis yang tertutup.

Kriteria selesai: court dideteksi dari gambar pada skenario uji, kalibrasi dapat direproduksi, dan kalibrasi gagal tidak menjadi hasil metrik valid. Validasi dasar sudut B03 dapat dikerjakan lebih dahulu; kesepakatan pemetaan ini bukan alasan menunda penolakan titik degenerat.

## M04 — Estimasi kecepatan (F04)

Prioritas: P1. Dependensi: B01, B05, M03; referensi pengukuran D05.

- [ ] Putuskan besaran yang dilaporkan: kecepatan proyeksi bidang, kecepatan saat kontak, atau estimasi ruang dengan model tambahan.
- [ ] Dokumentasikan asumsi geometri, waktu, smoothing, dan batas validitas.
- [ ] Hitung kecepatan dari data yang memenuhi syarat; tandai data tidak cukup tanpa mengganti angka.
- [ ] Bandingkan dengan referensi terukur dan laporkan MAE/bias serta kondisi kegagalan.
- [ ] Definisikan apakah statistik dihitung atas frame, pukulan, atau event bounce.

Kriteria selesai: label km/jam sesuai besaran yang benar-benar diestimasi, mempunyai evaluasi terhadap referensi, dan memenuhi ambang yang disepakati pada V01.

## M05 — IN/OUT berdasarkan kontak (F07)

Prioritas: P1. Dependensi: M03, M06, keputusan area bermain pada V01.

- [ ] Definisikan area aktif tunggal/ganda dan, bila termasuk lingkup, servis/rally.
- [ ] Tetapkan konvensi garis, titik/jejak kontak, jarak bertanda, dan ketidakpastian.
- [ ] Gunakan koordinat kontak yang valid untuk keputusan; sediakan hasil tidak dapat diputuskan jika kualitas tidak cukup.
- [ ] Uji kasus di dalam, di luar, dekat/sentuh garis, sudut, dan kalibrasi tidak valid.
- [ ] Evaluasi false-IN/false-OUT serta ketimpangan kelas; jangan menyimpulkan akurasi dari dominasi label IN.

Kriteria selesai: keputusan dapat dijelaskan dari area, koordinat kontak, dan kalibrasi yang digunakan. Mendeley tidak otomatis menjadi label tunggal/ganda siap pakai tanpa pemetaan konvensi.

## M06 — Deteksi waktu dan posisi kontak (F03)

Prioritas: P1. Dependensi: M02, D04, ground truth D05 untuk validasi deployment.

- [ ] Tetapkan ground truth frame/waktu bounce dan posisi kontak yang dapat diperiksa ulang.
- [ ] Evaluasi heuristik y, model bounce yang tersedia, atau pendekatan temporal lain pada data yang sama.
- [ ] Bedakan pantulan, pukulan raket, perubahan kamera, dan deteksi salah.
- [ ] Ukur error waktu dan posisi kontak; catat delay konfirmasi pada mode live.
- [ ] Hubungkan event kontak beserta kualitasnya ke M04/M05 dan schema hasil.

Kriteria selesai: keluaran mencakup waktu dan posisi kontak, bukan hanya puncak lintasan yang diasumsikan sebagai bounce. OpenSportsLab tetap opsional/ditunda sampai ada instruksi untuk menyiapkannya.

## Artefak yang diharapkan

Setiap eksperimen yang diterima menyimpan konfigurasi, identitas split, versi kode/model, seed, metrik, contoh gagal, dan batas operasional. Angka benchmark dan nama model final belum diisi karena belum ada hasil eksperimen proyek yang selesai.
