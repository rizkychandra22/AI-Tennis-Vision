# tools/ — Script evaluasi (bukan bagian app)

Script di folder ini **nggak ngubah kode `app/`**. Isinya cuma alat ukur buat ngebandingin
detector bola, metode bounce, dan deteksi lapangan pakai data berlabel.
**Belum ada training** di sini; yang dites adalah model pretrained.

Jalankan dari root project dengan venv aktif.

| Script | Fungsi |
| --- | --- |
| `debug_detect.py` | Cek kenapa bola nggak kedeteksi di 1 video: YOLO @640 vs @1280, mask warna HSV sebelum/sesudah `MORPH_OPEN`. Output gambar panel + `summary.txt`. |
| `eval_tracknet.py` | Ukur precision/recall/F1 deteksi bola + deteksi bounce di dataset TrackNet (label posisi bola & status bounce/pukulan). Bisa bandingin detector `repo`, `yolo1280`, `yolo_only`, `hsv_only`, `tracknet` dan metode bounce `repo`, `catboost`. |
| `run_video.py` | Jalankan pipeline upload ke **video apa saja** (misal rekaman HP), print ringkasan (kalibrasi, bounce, IN/OUT, speed, warning, waktu per tahap). `--overlay` bikin video + PNG tiap bounce di `debug_output/` buat dicek pakai mata. |
| `check_video_service.py` | Jalankan `video_service.process_video` (kode yang sama dengan endpoint upload) di 1 klip TrackNet berlabel, lalu bandingin bounce-nya dengan label. |
| `bench_tracknet.py` | Ukur kecepatan + akurasi tiap backend TrackNet (`torch`, `openvino`, `openvino_int8`, `openvino_bf16`) di mesin ini, lalu kasih rekomendasi `TRACKNET_BACKEND` buat `.env`. Model INT8 dibuat otomatis (kalibrasi pakai klip lain). Butuh `pip install openvino nncf "numpy<2"`. |
| `train_bounce_catboost.py` | Latih ulang model bounce CatBoost **cuma pakai game split train** (fitur & grid sama dengan training asli). `--event hit` buat model pukulan (dipakai speed), lalu bandingin dengan model pretrained di game4 (validation) dan game2/game5 (test). Baca `Label.csv` langsung dari `Dataset.zip`. Posisi TrackNet diambil dari `eval_output/frames_tracknet.csv`, jadi TrackNet nggak perlu dijalankan ulang. Model pretrained nggak ditimpa. |
| `eval_speed.py` | Evaluasi kecepatan rata-rata pukulan → pantulan di split TrackNet. Bandingin pipeline (TrackNet + CatBoost pukulan/pantulan + YOLO orang) dengan ORACLE (metode sama, event & posisi dari label), plus cakupan, titik awal kaki vs bola, dan YOLO 640 vs 1280. Dataset nggak punya speed asli, jadi ini bukan akurasi absolut. Pakai `--track-csv eval_output\frames_tracknet.csv` biar TrackNet nggak jalan ulang. |
| `test_court.py` | Deteksi 14 titik lapangan otomatis (TennisCourtDetector) + homography. Ngeluarin `calibration_corners` yang bisa langsung dipakai `POST /api/v1/analysis/analyze`. Bisa juga ngukur akurasi di dataset court keypoints. |

## Contoh

```
python tools\debug_detect.py "C:\path\video.mp4"

python tools\eval_tracknet.py "C:\path\TrackNet\game1" --max-clips 2 --detectors repo,tracknet --bounce repo,catboost

# split uji proyek (game2 + game5, dari datasets/prepared/tracknet_splits.json), semua klip
python tools\eval_tracknet.py "C:\path\TrackNet" --split test --max-clips 0 --detectors tracknet --bounce repo,catboost --tracknet-backend openvino

python tools\train_bounce_catboost.py "C:\path\Dataset.zip"

python tools\run_video.py "C:\path\rally.mp4" --overlay

python tools\test_court.py "C:\path\TrackNet\game1\Clip1"
python tools\test_court.py --dataset datasets\court_keypoints --max-images 50
```

Kebutuhan:
- `eval_tracknet.py --detectors tracknet` : bobot `models/tracknet.pt`; detector-nya sama persis dengan app (`app/vision/tracknet_detector.py`), backend lewat `--tracknet-backend`
- `eval_tracknet.py --tracker` : `none` (default, sama dengan jalur upload: posisi = deteksi asli) atau `repo` (`BallTracker` lama, extrapolasi tanpa batas) buat ngulang angka lama
- `eval_tracknet.py --split / --games` : filter game, misal `--split test` atau `--games game2,game5`. Ringkasan juga ditulis ke `eval_output/summary.json`
- `eval_tracknet.py --bounce catboost` : `models/ctb_regr_bounce.cbm` + `pip install catboost`
- `test_court.py` : clone `https://github.com/yastrebksv/TennisCourtDetector` di sebelah folder project + bobot court di `models/` (nama file mengandung `court`)

Output (`debug_output/`, `eval_output/`, `court_output/`) jangan di-commit.

## Hasil split uji (7 Des 2026)

Hasil lengkap game2 + game5 (23 klip, 4.186 frame, 112 bounce) ada di
[tasks/report/02](../tasks/report/02-evaluasi-deteksi-bola-dan-pantulan.md): TrackNet F1 97,8% (precision 98,6%), CatBoost bounce 110/112,
heuristik bounce repo F1 45,1% walaupun dikasih posisi sempurna. CatBoost yang dilatih ulang tanpa game uji (`train_bounce_catboost.py --tune-threshold`, threshold 0,35 dipilih di game4): F1 87,6% (posisi label) / 83,4% (posisi TrackNet), angka yang nggak bocor. Angka game1 di bawah disimpan sebagai riwayat.

## Hasil sementara (3 Des 2026)

Dataset TrackNet `game1`, Clip1 + Clip10 (316 frame, 8 bounce), toleransi 7 px, bounce ±2 frame, CPU laptop.

**Deteksi bola**

| Detector | Precision | Recall | F1 | fps (CPU) |
| --- | --- | --- | --- | --- |
| repo (YOLO COCO @640 + HSV) | 0% | 0% | 0% | 21 |
| yolo1280 | 7,3% | 100% | 13,6% | 8,6 |
| TrackNet pretrained | 96,5% | 98,7% | 97,6% | 0,3 |

**Deteksi bounce**

| Sumber posisi bola | Metode | Benar / asli | Bounce palsu di momen pukulan | F1 |
| --- | --- | --- | --- | --- |
| TrackNet | repo (local max y) | 2 / 8 | 4 | 28,6% |
| TrackNet | CatBoost | 7 / 8 | 0 | 93,3% |
| ORACLE (posisi asli label) | repo | 2 / 8 | 4 | 28,6% |
| ORACLE (posisi asli label) | CatBoost | 7 / 8 | 0 | 93,3% |

**Deteksi lapangan** (`test_court.py`, TennisCourtDetector pretrained, game1/Clip1, 5 frame)

| Titik ketemu | Error konsistensi | Geser pojok antar frame | Waktu |
| --- | --- | --- | --- |
| 14/14 di semua frame | 1,1-1,9 px | 0,7 px | +-1,3 s/frame (CPU) |

Pembanding: tebakan `set_default_perspective` di `court.py` meleset 100-180 px dari pojok aslinya di klip ini.

## Catatan penting

1. **Data bocor:** TrackNet & CatBoost pretrained dilatih pakai dataset TrackNet ini juga, jadi skor di atas kemungkinan terlalu bagus. Perlu tes di video yang belum pernah dilihat model (idealnya rekaman HP).
2. **BounceDetector repo** tetap 2/8 walaupun dikasih posisi bola sempurna (baris ORACLE), dan 4 "bounce"-nya sebenarnya momen pukulan raket. Logikanya perlu diganti, bukan cuma deteksi bolanya.
3. **Kecepatan:** TrackNet torch di CPU ±0,3-0,5 fps; OpenVINO FP32 ±1 fps (hasil identik); OpenVINO INT8 ±2,4 fps (`tools/bench_tracknet.py`). Mode upload jalan di background; mode live butuh GPU atau model lebih ringan.
4. **Lisensi:** repo yastrebksv (TrackNet, TennisCourtDetector, model pretrained) nggak punya file lisensi. Perlu dikonfirmasi sebelum dipakai di produk/lomba.
5. Angka game1 di atas cuma 2 klip dan masih pakai `BallTracker` lama. Pakai angka split uji di laporan 02.
