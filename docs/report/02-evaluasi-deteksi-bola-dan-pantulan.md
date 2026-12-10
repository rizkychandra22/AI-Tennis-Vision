# Laporan Evaluasi Deteksi Bola dan Pantulan — Split Uji TrackNet

Tanggal: **7 Desember 2026**  
Penyusun: **Prima Pratama** (jalur video rekaman/upload)  
Ruang lingkup: pengukuran model pretrained yang dipakai jalur upload. Tidak ada training atau fine-tuning.

## Ringkasan

TrackNet pretrained dan model pantulan CatBoost bekerja jauh lebih baik daripada baseline repository pada split uji proyek (game2 dan game5). Namun, bobot pretrained tersebut dilatih dengan pengacakan frame dari **seluruh** game dataset TrackNet, termasuk game2 dan game5. Karena itu, angka bobot pretrained adalah bukti bahwa integrasi berjalan benar dan merupakan batas atas, **bukan** bukti generalisasi ke video baru.

Untuk pantulan, kebocoran ini sudah diukur. CatBoost yang dilatih ulang hanya pada game split `train`, dengan threshold yang dipilih pada game validation, mencapai F1 87,6% pada game2/game5 dengan posisi label dan 83,4% dengan posisi TrackNet. Model pretrained yang bocor mencapai 96,1% dan 94,0% pada data yang sama. Untuk TrackNet, angka tanpa kebocoran belum ada.

Evaluasi juga menemukan bahwa `BallTracker` lama meneruskan extrapolasi tanpa batas saat bola hilang. Akibatnya muncul titik bola palsu, termasuk di luar layar. Jalur upload sudah tidak memakai extrapolasi tersebut sejak PR #5. Setelah perubahan itu, precision TrackNet naik dari 96,5% menjadi 98,6% dan tidak ada lagi posisi pada frame tanpa bola. Jalur live masih memakai `BallTracker` (B02).

## Data dan cara uji

| Item | Nilai |
| --- | --- |
| Data | TrackNet split `test` menurut [`tracknet_splits.json`](../../datasets/prepared/tracknet_splits.json): game2 + game5 |
| Jumlah | 23 klip, 4.186 frame, 112 pantulan berlabel (status 2) |
| Toleransi | posisi bola ≤ 7 px; pantulan ±2 frame |
| Konvensi metrik bola | mengikuti paper TrackNet: prediksi yang meleset > 7 px dihitung FP, bukan FN |
| Mesin | laptop CPU Intel i5-11400H, TrackNet backend OpenVINO FP32 |
| Script | [`tools/eval_tracknet.py`](../../tools/eval_tracknet.py) |

Perintah:

```
python tools\train_bounce_catboost.py <Dataset.zip atau folder TrackNet> --tune-threshold
python tools\eval_tracknet.py <folder TrackNet> --split test --max-clips 0 --detectors repo,tracknet --bounce repo,catboost --tracknet-backend openvino --tracker repo
python tools\eval_tracknet.py <folder TrackNet> --split test --max-clips 0 --detectors tracknet --bounce repo,catboost --tracknet-backend openvino
```

`--tracker repo` memakai `BallTracker` lama (perilaku jalur upload sebelum PR #5). Default `--tracker none` sama dengan jalur upload sekarang: posisi bola hanya dari deteksi asli. Run pertama dijalankan dengan versi script sebelum opsi `--tracker` ada; perilakunya sama dengan `--tracker repo`.

## Hasil — pipeline lama (`--tracker repo`)

### Deteksi bola

| Detector | Precision | Recall | F1 | Median error | fps |
| --- | --- | --- | --- | --- | --- |
| repo (YOLO COCO @640 + fallback HSV) | 4,1% | 81,1% | 7,9% | 2,2 px | 19,9 |
| TrackNet pretrained | 96,5% | 98,8% | 97,6% | 1,4 px | 1,05 |

Recall 81,1% pada detector repo bukan berarti bola sering ditemukan. Detector tersebut hampir selalu mengeluarkan posisi, tetapi posisinya salah, sehingga tercatat sebagai FP. Posisi benar hanya 172 dari 4.128 frame berbola (4,2%).

TrackNet per tingkat visibilitas label:

| Visibilitas | Posisi benar / frame |
| --- | --- |
| 1 — terlihat jelas | 3.754 / 3.883 (96,7%) |
| 2 — sulit terlihat | 223 / 234 (95,3%) |
| 3 — tertutup | 7 / 11 (sampel kecil) |
| 0 — bola tidak ada | 49 dari 58 frame tetap diberi posisi (FP) |

### Pantulan

| Sumber posisi | Metode | Benar / label | Precision | Recall | F1 | Pantulan palsu pada momen pukulan |
| --- | --- | --- | --- | --- | --- | --- |
| repo | repo (puncak y) | 19 / 112 | 18,1% | 17,0% | 17,5% | 15 |
| repo | CatBoost | 18 / 112 | 14,0% | 16,1% | 14,9% | 15 |
| TrackNet | repo (puncak y) | 45 / 112 | 42,1% | 40,2% | 41,1% | 53 |
| TrackNet | CatBoost | 110 / 112 | 90,2% | 98,2% | 94,0% | 5 |
| ORACLE (posisi label) | repo (puncak y) | 51 / 112 | 44,7% | 45,5% | 45,1% | 52 |
| ORACLE (posisi label) | CatBoost | 110 / 112 | 94,0% | 98,2% | 96,1% | 2 |

Baris ORACLE memberi posisi bola sempurna dari label kepada metode pantulan. Heuristik puncak y dari repository tetap hanya mencapai F1 45,1%, dan 52 kandidatnya adalah momen pukulan raket. Masalahnya ada pada logika pantulan, bukan hanya pada deteksi bola.

## Hasil — jalur upload sekarang (`--tracker none`)

### Deteksi bola

| Pipeline | Precision | Recall | F1 | Median error | Posisi pada frame tanpa bola |
| --- | --- | --- | --- | --- | --- |
| TrackNet + `BallTracker` lama | 96,5% | 98,8% | 97,6% | 1,4 px | 49 dari 58 |
| TrackNet, deteksi asli saja | 98,6% | 97,1% | 97,8% | 1,4 px | 0 dari 58 |

Precision naik karena posisi tebakan hilang; game5/Clip15 naik dari 72,1% menjadi 98,4%. Recall turun karena sebagian titik tebakan sebelumnya kebetulan berada ≤ 7 px dari bola sehingga dihitung benar.

Per tingkat visibilitas, posisi benar / frame:

| Visibilitas | `BallTracker` lama | Deteksi asli saja |
| --- | --- | --- |
| 1 — terlihat jelas | 3.754 / 3.883 (96,7%) | 3.731 / 3.883 (96,1%) |
| 2 — sulit terlihat | 223 / 234 (95,3%) | 214 / 234 (91,5%) |
| 3 — tertutup | 7 / 11 | 7 / 11 |

Kontinuitas lintasan: 120 frame berbola tidak mendapat posisi.

- 46 di antaranya adalah dua frame awal setiap klip, karena TrackNet membutuhkan tiga frame berurutan.
- Sisanya 74 frame dalam 59 celah di tengah klip, dengan celah terpanjang 3 frame (46 celah hanya 1 frame).

### Pantulan

| Sumber posisi | Metode | Benar / label | Precision | Recall | F1 | Pantulan palsu pada momen pukulan |
| --- | --- | --- | --- | --- | --- | --- |
| TrackNet | repo (puncak y) | 45 / 112 | 42,5% | 40,2% | 41,3% | 53 |
| TrackNet | CatBoost | 110 / 112 | 90,2% | 98,2% | 94,0% | 5 |

Hasil CatBoost sama persis dengan pipeline lama karena model tersebut menginterpolasi celah sendiri. Baris ORACLE tidak berubah karena tidak memakai detector. Tiga pantulan palsu CatBoost pada game5/Clip15 tetap ada, jadi penyebabnya bukan extrapolasi.

## Model pantulan dilatih ulang pada split `train`

Script: [`tools/train_bounce_catboost.py`](../../tools/train_bounce_catboost.py).

Yang sama dengan training asli (`bounce_train.py`): 12 fitur lag, target status 2, `CatBoostRegressor` RMSE, dan grid 72 kombinasi. Yang berbeda:

- Data training hanya game1, 3, 6, 7, 8, 9, 10 (65 klip, 12.400 baris, 353 pantulan).
- Frame visibilitas 0 tidak dipakai sebagai fitur.
- Seed 5.

Parameter terpilih: depth 6, learning rate 0,1, l2 3, 150 iterasi. Waktu training 39 detik di CPU.

Penilaian memakai `CatBoostBounceDetector` dari backend (smoothing dan threshold 0,45 yang sama dengan jalur upload). Posisi TrackNet diambil dari `frames_tracknet.csv` run `--tracker none`. Model pretrained yang dinilai dengan script ini menghasilkan angka yang sama persis dengan `eval_tracknet.py` (110/112), sehingga kedua cara penilaian setara.

| Model | Split | Posisi | Benar / label | Precision | Recall | F1 | Palsu pada pukulan |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pretrained (bocor) | validation (game4) | label | 52 / 54 | 88,1% | 96,3% | 92,0% | 2 |
| Pretrained (bocor) | test (game2, game5) | label | 110 / 112 | 94,0% | 98,2% | 96,1% | 2 |
| Pretrained (bocor) | test | TrackNet | 110 / 112 | 90,2% | 98,2% | 94,0% | 5 |
| Dilatih ulang (`train` saja) | validation | label | 48 / 54 | 82,8% | 88,9% | 85,7% | 4 |
| Dilatih ulang (`train` saja) | test | label | 88 / 112 | 92,6% | 78,6% | 85,0% | 2 |
| Dilatih ulang (`train` saja) | test | TrackNet | 84 / 112 | 88,4% | 75,0% | 81,2% | 5 |
| Dilatih ulang, threshold 0,35 | validation | label | 51 / 54 | 81,0% | 94,4% | 87,2% | 6 |
| Dilatih ulang, threshold 0,35 | test | label | 95 / 112 | 90,5% | 84,8% | **87,6%** | 4 |
| Dilatih ulang, threshold 0,35 | test | TrackNet | 93 / 112 | 83,8% | 83,0% | **83,4%** | 8 |

Threshold 0,35 dipilih dari F1 tertinggi pada game4 (opsi `--tune-threshold`, rentang 0,20–0,70, posisi label). Game uji tidak dipakai untuk memilih. Hasil validation per threshold:

| Threshold | 0,30 | 0,35 | 0,40 | 0,45 | 0,50 |
| --- | --- | --- | --- | --- | --- |
| F1 game4 | 86,0% | 87,2% | 86,7% | 85,7% | 81,9% |

Catatan:

- Dengan threshold 0,45, penurunan terutama ada pada recall (98,2% → 78,6%), sementara precision hampir sama. Threshold 0,35 menaikkan recall uji menjadi 84,8% dengan precision turun menjadi 90,5%.
- Game4 hanya berisi 54 pantulan dan F1 pada 0,30–0,45 berbeda kurang dari 1,5 poin. Pilihan threshold ini belum stabil.
- Angka validation pada baris threshold 0,35 optimistis karena dipakai untuk memilih.
- Baris TrackNet pada model baru tetap memakai posisi TrackNet pretrained yang bocor.
- Heuristik puncak y tetap jauh di bawah (F1 45,1% dengan posisi label).
- Jalur upload tetap memakai model pretrained. Model itu dilatih dengan data lebih banyak; yang bocor adalah angka evaluasinya, bukan berarti modelnya lebih buruk. Angka 85,0%/81,2% adalah perkiraan jujur untuk pendekatan ini pada video siaran sejenis dataset TrackNet. Kinerja pada video kamera HP tetap belum diketahui.

Model hasil training (`models/ctb_bounce_split_train.cbm`) tidak di-commit. Dua run dengan seed yang sama menghasilkan parameter dan seluruh angka evaluasi yang sama persis. Hash file berbeda (`bd3c9740…` dan `2473fe0e…`) karena CatBoost menyimpan ID unik per model, sehingga keterulangan diperiksa dari prediksi, bukan hash file.

## Temuan

### Extrapolasi tanpa batas pada `BallTracker`

Seluruh 49 posisi yang diberikan pada frame tanpa bola (visibilitas 0) mengikuti pola kecepatan konstan yang persis. Pada game5/Clip15, posisi palsu berlanjut 39 frame berturut-turut sampai y = −59 px, di luar frame. Penyebabnya: [`ball_tracker.py`](../../app/vision/ball_tracker.py) memasukkan titik prediksi kembali ke riwayat, sehingga syarat "celah 1–2 frame" selalu terpenuhi. Sebagian FP "meleset" pada frame berbola juga dapat berasal dari extrapolasi setelah deteksi hilang.

Jalur upload sejak PR #5 hanya memakai deteksi asli (`pipeline.gap_fill`). Pengujian ada pada `tests/test_video_upload.py` (`test_trajectory_contains_only_real_detections`). Jalur live masih memakai `BallTracker`; perbaikannya tercatat pada B02.

Karena celah di tengah klip paling panjang 3 frame, pengisian celah pendek yang dibatasi dan diberi penanda "terprediksi" dapat dipertimbangkan pada B02/M02. Bentuknya bukan extrapolasi tanpa batas seperti `BallTracker` lama.

### Kebocoran data pada bobot pretrained

- TrackNet (`gt_gen.py` di repository yastrebksv/TrackNet) menggabungkan frame semua game, mengacaknya (`df.sample(frac=1)`), lalu membagi 70/30.
- Model pantulan (`bounce_train.py`) memakai semua game dengan `train_test_split(test_size=0.25, random_state=5)`.
- Akibatnya sebagian besar frame game2/game5 ikut dipakai training, dan sisanya bertetangga langsung dengan frame training.

Split proyek per game hanya bermakna untuk model yang dilatih ulang dengan split tersebut. Kriteria M02 "dievaluasi pada data yang tidak dipakai tuning" belum terpenuhi.

### Biaya inferensi

TrackNet adalah tahap paling mahal. Pada uji `pipeline.timings_s` di lingkungan pengembangan (OpenVINO INT8, 45 frame), `ball_detection` sekitar 92% dari total waktu. Hasil `tools/bench_tracknet.py` pada mesin yang sama:

| Backend | Waktu per frame | Percepatan | Catatan |
| --- | --- | --- | --- |
| torch | 2.124 ms | 1,0× | baseline |
| openvino (FP32) | 1.180 ms | 1,8× | hasil identik dengan torch |
| openvino_int8 | 415 ms | 5,1× | F1 95,7% pada klip uji benchmark |

Pada evaluasi panjang, fps turun dari sekitar 1,0 menjadi 0,3 saat laptop throttling. Angka fps perlu dicatat bersama kondisi daya mesin.

## Bobot yang diuji

| File | Sumber | SHA-256 |
| --- | --- | --- |
| `models/tracknet.pt` | yastrebksv/TrackNet, `model_best.pt` | `c735bc1a1b13a35f179c6492f778ef4ebb9bffd512a96f4d970b32e076653076` |
| `models/ctb_regr_bounce.cbm` | yastrebksv/TennisProject | `f525c96b843e47e261a4ea3fbe80f3498980c19821ac41a34b2299a0950ec531` |
| `models/court_model.pt` | yastrebksv/TennisCourtDetector | `09aa8c4338459ba1d643f2dc329f45f464dedec3720fccc1a4abfd1f7b464d04` |

## Tindak lanjut yang disarankan

1. Bila model pantulan yang dilatih ulang akan dipakai, latih model akhir dengan game train + validation dan threshold 0,35, lalu bandingkan dengan model pretrained pada video kamera HP.
2. Uji pada video kamera HP berlabel (V03). Ini satu-satunya cara menilai TrackNet pretrained tanpa melatih ulang. Melatih ulang TrackNet per game membutuhkan GPU.
3. Perbaiki `BallTracker` pada jalur live (B02), atau samakan pendekatannya dengan jalur upload pada B08.
4. Tetapkan definisi kecepatan (M04) sebelum angka kecepatan dipakai sebagai klaim.

Laporan ini mencatat hasil pengukuran. Tindak lanjut di atas belum dikerjakan.
