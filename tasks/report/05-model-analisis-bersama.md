# Model analisis bersama: bounce, speed, dan IN/OUT

Tanggal: **10 Desember 2026**  
Branch: `feat/models-refactor-analysis`

## Perubahan

- Upload dan live memakai `AnalysisEngine` serta konfigurasi model bounce yang sama.
- Default lokal bounce beralih ke `models/ctb_bounce_split_train.cbm`, dilatih hanya dari game split `train`. Threshold 0,35 dipilih menggunakan game4 (`validation`).
- Model lama `ctb_regr_bounce.cbm` tetap menjadi fallback pada threshold 0,45; pemakaiannya dicatat sebagai peringatan. Jika kedua bobot CatBoost tidak tersedia, engine memakai heuristik repository.
- Hasil menyertakan `pipeline.bounce_diagnostics`: jumlah posisi bola, jumlah window fitur, jumlah skor kandidat, skor tertinggi, threshold, jumlah frame, serta gap terpanjang. Jika model tidak membuat kandidat, `pipeline.warnings` menyebutkan hasil itu dan nilai skor yang diamati.
- Timing pemrosesan bounce dan speed diukur dari engine, bukan dibagi dengan proporsi perkiraan.
- Speed dan IN/OUT tetap `null` tanpa homography court yang valid. Sistem tidak mengubah kalibrasi gagal menjadi koordinat, kelas, atau angka kecepatan buatan.

## Hasil model bounce

Training lokal memakai 12.400 baris fitur dari 65 klip game1, game3, game6, game7, game8, game9, dan game10. Parameter terpilih: depth 6, learning rate 0,1, L2 3, dan 150 iterasi. Model: `models/ctb_bounce_split_train.cbm` (SHA-256 `fad66041740bd3379f187792f8b58e3fade8bc05067e2ed0384f0b74729b6af7`). Artifact baru saat ini untracked dan belum di-stage; sertakan artifact ketika perubahan runtime akan dibagikan. Dataset sumber tidak perlu di-commit.

| Evaluasi | Precision | Recall | F1 | TP / label |
| --- | ---: | ---: | ---: | ---: |
| Validation, threshold 0,35, posisi label | 81,0% | 94,4% | 87,2% | 51 / 54 |
| Test, threshold 0,35, posisi label | 90,5% | 84,8% | 87,6% | 95 / 112 |
| Test, threshold 0,35, posisi TrackNet | 83,8% | 83,0% | 83,4% | 93 / 112 |

Threshold dipilih hanya dari validation. Test tidak dipakai untuk tuning. Evaluasi pretrained yang tercantum di laporan 02 mengalami kebocoran game; angka itu bukan pembanding generalisasi yang adil.

## Pemeriksaan hasil `test-up-01.mp4`

Video aslinya tidak ada di workspace; yang tersedia adalah hasil JSON sebelumnya, berisi 61 frame dan 28 posisi bola. TrackNet berhenti memberi posisi di beberapa rentang panjang dan kemudian memberi titik yang meloncat jauh atau berada di objek diam. Kedua model bounce—model train-only dan pretrained—tidak menghasilkan kandidat pada lintasan yang tersimpan. Untuk model baru, hanya 11 window fitur yang dapat dihitung dan skor tertinggi `0,0036`, jauh di bawah threshold `0,35`. Menurunkan threshold untuk memaksa satu event tidak didukung bukti ini.

Court detector berhasil pada **0 dari 5** frame sampel. Laporan pemeriksaan video juga menyebut satu pojok lapangan keluar dari frame dan hasil letterbox tidak stabil. Karena itu IN/OUT dan speed tidak dapat dihitung secara bertanggung jawab dari klip ini. Ini bukan kegagalan classifier IN/OUT atau rumus speed: keduanya membutuhkan proyeksi lapangan yang terkalibrasi. Speed juga membutuhkan pasangan pukulan dan pemain.

## Batas dan langkah berikutnya

- Hasil bounce pada video siaran TrackNet belum membuktikan performa pada video HP. Untuk fine-tuning domain HP perlu file video asli dan label frame bola/bounce, termasuk contoh tidak ada bola dan pantulan dekat garis.
- Evaluasi IN/OUT membutuhkan titik kontak berlabel serta kalibrasi yang terlihat dan stabil. Data Mendeley saat ini tidak menyediakan anotasi frame kontak yang siap dibandingkan langsung.
- Evaluasi speed membutuhkan video dengan geometri court valid dan nilai referensi terukur. Dataset TrackNet tidak memiliki ground truth speed.
- Server yang memerlukan model hasil training harus menerima artifact ini atau menyediakan path model lain lewat environment; dataset tetap tidak perlu di-commit.

Pengecekan yang dilakukan: training CatBoost di split yang dipisah per game, evaluasi validation/test yang disediakan script, pembacaan ulang lintasan tersimpan dengan model baru dan lama, `compileall`, dan `git diff --check`. Test suite tidak dijalankan.
