# 03 — Model dan pipeline analisis

[Indeks tasks](README.md) · [Ketentuan fitur](../docs/01-ketentuan-proyek.md). Status: **belum selesai**. Bobot tersedia tidak berarti model telah diintegrasikan atau divalidasi.

## M01 — Environment eksperimen dan baseline model

Prioritas: P1. Dependensi: D04, D06.

Status: **sebagian**. Bobot pretrained TrackNet, CatBoost, dan court dijalankan dari kode backend (`app/vision/tracknet_detector.py`, `bounce_catboost.py`, `court_detector.py`) tanpa kode eksperimen lama. Baseline tercatat pada [laporan 02](report/02-evaluasi-deteksi-bola-dan-pantulan.md). Versi dependency dan lockfile belum dicatat.

- [ ] Tetapkan environment eksperimen yang kompatibel dengan kode referensi dan backend tujuan.
- [ ] Catat asal/checksum bobot, arsitektur, input/output shape, normalisasi, dan versi dependency. Asal dan SHA-256 sudah ada di laporan 02; versi dependency belum.
- [x] Jalankan smoke test bobot YOLO, TrackNet, dan bounce yang dipilih pada input yang diketahui. Bukti: `tools/eval_tracknet.py` dan `tools/check_video_service.py` pada klip TrackNet berlabel.
- [x] Rekam baseline akurasi dan biaya inferensi sebelum fine-tuning. Bukti: [laporan 02](report/02-evaluasi-deteksi-bola-dan-pantulan.md) dan `tools/bench_tracknet.py`; angka akurasi bocor (lihat M02).
- [ ] Putuskan cara memisahkan bobot asli dan hasil eksperimen tanpa merusak konfigurasi runtime.

Kriteria selesai: eksperimen bisa diulang dari manifest/config dan menghasilkan laporan baseline. Kegagalan memuat model dinyatakan jelas, bukan diam-diam dianggap keberhasilan fallback.

## M02 — Deteksi dan tracking bola (F01–F02)

Prioritas: P1. Dependensi: M01, B02, D04.

Status: **sebagian**. TrackNet dipilih untuk jalur upload (`VIDEO_DETECTOR=tracknet`). Pada split uji game2/game5: TrackNet F1 97,8% (precision 98,6%, recall 97,1%) vs detector repo F1 7,9%. Kriteria "data yang tidak dipakai tuning" **belum terpenuhi**: bobot pretrained dilatih dengan pengacakan frame dari semua game, termasuk game2/game5 ([laporan 02](report/02-evaluasi-deteksi-bola-dan-pantulan.md)).

- [x] Evaluasi YOLO umum terhadap TrackNet pada split yang sama dan kondisi bola kecil/blur/occlusion. Kondisi diwakili label visibilitas TrackNet (jelas/sulit/tertutup).
- [ ] Sesuaikan class mapping dengan bobot yang dipilih, bukan selalu kelas COCO 32.
- [x] Integrasikan inferensi temporal TrackNet bila hasil eksperimen mendukung pemilihannya. Lingkup: jalur upload; live masih YOLO.
- [ ] Bedakan titik terdeteksi, terprediksi, dan hilang pada data lintasan. Upload hanya menyimpan titik terdeteksi; frame hilang tidak punya penanda eksplisit.
- [x] Rekam error lokalisasi, precision/recall, kontinuitas lintasan, dan waktu inferensi. Bukti: laporan 02 (median error 1,4 px, celah deteksi di tengah klip paling panjang 3 frame, biaya per backend).

Kriteria selesai: model terpilih terhubung ke pipeline dan dievaluasi pada data yang tidak dipakai tuning. Fallback HSV tetap diberi identitas/kualitas tersendiri jika dipertahankan. Roboflow yang ditunda bukan alasan untuk mengklaim fine-tuning sudah dilakukan.

## M03 — Deteksi court dan kalibrasi (F05–F06)

Prioritas: P1. Dependensi: D04, M01, B03.

Status: **sebagian (upload)**. Deteksi court otomatis memakai bobot TennisCourtDetector pretrained pada 5 frame tersebar (`VIDEO_COURT_SAMPLES`). Hasil diterima bila jitter pojok antar frame ≤ `VIDEO_COURT_MAX_JITTER_PX`. Uji game1/Clip1: 14/14 titik, jitter 0,7 px, error konsistensi 1,1–1,9 px ([tools/README](../tools/README.md)). Evaluasi pada split court proyek dan skenario sulit belum dilaporkan.

- [x] Pastikan pemetaan urutan 14 keypoint dataset ke titik referensi lapangan. Bukti: `REFER_KPS` dan `SINGLES_IDX` pada [court_detector.py](../app/vision/court_detector.py), hasil identik dengan pipeline asli TennisCourtDetector.
- [ ] Siapkan/evaluasi model court; tentukan mekanisme koreksi manual saat deteksi kurang baik. Model tersedia dan `calibration_corners` manual didahulukan; evaluasi split court belum.
- [x] Hubungkan deteksi ke homografi yang tervalidasi dan catat error pemetaan. `pipeline.court` mencatat `frames_ok`, `frames_tried`, `jitter_px`, dan `reproj_err_px`.
- [ ] Catat ukuran frame, mode lapangan, kualitas, dan identitas/versi kalibrasi.
- [ ] Uji perubahan resolusi, kamera bergeser, dan garis yang tertutup.

Kriteria selesai: court dideteksi dari gambar pada skenario uji, kalibrasi dapat direproduksi, dan kalibrasi gagal tidak menjadi hasil metrik valid. Validasi dasar sudut B03 dapat dikerjakan lebih dahulu; kesepakatan pemetaan ini bukan alasan menunda penolakan titik degenerat.

## M04 — Estimasi kecepatan (F04)

Prioritas: P1. Dependensi: B01, B05, M03; referensi pengukuran D05.

Status: **sebagian (upload)**. Jalur upload melaporkan kecepatan rata-rata dari kaki pemain yang memukul ke titik pantulan di bidang lapangan (`speed_method: avg_hit_to_bounce`). Pada split uji TrackNet, pipeline memberi kecepatan pada 68,3% pantulan yang memiliki kecepatan ORACLE, dengan median selisih 1,1% (urutan pemilihan pukulan dipilih pada game4). Belum ada referensi terukur; lihat [laporan 04](report/04-evaluasi-kecepatan-pukulan-ke-pantulan.md). Jalur live belum berubah.

- [x] Putuskan besaran yang dilaporkan: kecepatan proyeksi bidang, kecepatan saat kontak, atau estimasi ruang dengan model tambahan. Upload: kecepatan rata-rata bidang dari pukulan ke pantulan (keputusan diserahkan ke jalur upload oleh pemilik frontend/live).
- [x] Dokumentasikan asumsi geometri, waktu, smoothing, dan batas validitas. [Laporan 04](report/04-evaluasi-kecepatan-pukulan-ke-pantulan.md) dan [video-api](../docs/video-api.md).
- [x] Hitung kecepatan dari data yang memenuhi syarat; tandai data tidak cukup tanpa mengganti angka. Upload: empat syarat; gagal → `null` dengan alasan di `pipeline.speed`.
- [ ] Bandingkan dengan referensi terukur dan laporkan MAE/bias serta kondisi kegagalan. Baru dibandingkan dengan ORACLE dari label; referensi terukur menunggu D05.
- [x] Definisikan apakah statistik dihitung atas frame, pukulan, atau event bounce. Per event pantulan; ringkasan dari pantulan yang memiliki kecepatan.

Kriteria selesai: label km/jam sesuai besaran yang benar-benar diestimasi, mempunyai evaluasi terhadap referensi, dan memenuhi ambang yang disepakati pada V01.

## M05 — IN/OUT berdasarkan kontak (F07)

Prioritas: P1. Dependensi: M03, M06, keputusan area bermain pada V01.

- [ ] Definisikan area aktif tunggal/ganda dan, bila termasuk lingkup, servis/rally. Upload sudah menerima `game_mode` (singles/doubles, default singles) dan diuji oleh `test_game_mode_changes_alley_bounce_decision`; keputusan mode untuk produk, servis/rally, dan jalur live belum.
- [ ] Tetapkan konvensi garis, titik/jejak kontak, jarak bertanda, dan ketidakpastian.
- [ ] Gunakan koordinat kontak yang valid untuk keputusan; sediakan hasil tidak dapat diputuskan jika kualitas tidak cukup.
- [ ] Uji kasus di dalam, di luar, dekat/sentuh garis, sudut, dan kalibrasi tidak valid.
- [ ] Evaluasi false-IN/false-OUT serta ketimpangan kelas; jangan menyimpulkan akurasi dari dominasi label IN.

Kriteria selesai: keputusan dapat dijelaskan dari area, koordinat kontak, dan kalibrasi yang digunakan. Mendeley tidak otomatis menjadi label tunggal/ganda siap pakai tanpa pemetaan konvensi.

## M06 — Deteksi waktu dan posisi kontak (F03)

Prioritas: P1. Dependensi: M02, D04, ground truth D05 untuk validasi deployment.

- [ ] Tetapkan ground truth frame/waktu bounce dan posisi kontak yang dapat diperiksa ulang.
- [x] Evaluasi heuristik y, model bounce yang tersedia, atau pendekatan temporal lain pada data yang sama. Bukti: [laporan 02](report/02-evaluasi-deteksi-bola-dan-pantulan.md). Dengan posisi label sempurna, heuristik y F1 45,1% (52 kandidat adalah momen pukulan). CatBoost pretrained F1 96,1%, tetapi angka ini bocor. CatBoost yang dilatih ulang hanya pada game `train` (`tools/train_bounce_catboost.py`), dengan threshold 0,35 yang dipilih pada game4, mencapai F1 87,6% dengan posisi label dan 83,4% dengan posisi TrackNet pada game2/game5. Jalur upload tetap memakai model pretrained.
- [ ] Bedakan pantulan, pukulan raket, perubahan kamera, dan deteksi salah.
- [ ] Ukur error waktu dan posisi kontak; catat delay konfirmasi pada mode live.
- [ ] Hubungkan event kontak beserta kualitasnya ke M04/M05 dan schema hasil.

Kriteria selesai: keluaran mencakup waktu dan posisi kontak, bukan hanya puncak lintasan yang diasumsikan sebagai bounce. OpenSportsLab tetap opsional/ditunda sampai ada instruksi untuk menyiapkannya.

## Artefak yang diharapkan

Setiap eksperimen yang diterima menyimpan konfigurasi, identitas split, versi kode/model, seed, metrik, contoh gagal, dan batas operasional. Angka benchmark dan nama model final belum diisi karena belum ada hasil eksperimen proyek yang selesai.
