# tools/ — Script evaluasi (bukan bagian app)

Script di folder ini **nggak ngubah kode `app/`**. Isinya cuma alat ukur buat ngebandingin
detector bola, metode bounce, dan deteksi lapangan pakai data berlabel.
**Belum ada training** di sini; yang dites adalah model pretrained.

Jalankan dari root project dengan venv aktif.

| Script | Fungsi |
| --- | --- |
| `debug_detect.py` | Cek kenapa bola nggak kedeteksi di 1 video: YOLO @640 vs @1280, mask warna HSV sebelum/sesudah `MORPH_OPEN`. Output gambar panel + `summary.txt`. |
| `eval_tracknet.py` | Ukur precision/recall/F1 deteksi bola + deteksi bounce di dataset TrackNet (label posisi bola & status bounce/pukulan). Bisa bandingin detector `repo`, `yolo1280`, `yolo_only`, `hsv_only`, `tracknet` dan metode bounce `repo`, `catboost`. |
| `check_video_service.py` | Jalankan `video_service.process_video` (kode yang sama dengan endpoint upload) di 1 klip TrackNet berlabel, lalu bandingin bounce-nya dengan label. |
| `bench_tracknet.py` | Ukur kecepatan + akurasi tiap backend TrackNet (`torch`, `openvino`, `openvino_int8`, `openvino_bf16`) di mesin ini, lalu kasih rekomendasi `TRACKNET_BACKEND` buat `.env`. Model INT8 dibuat otomatis (kalibrasi pakai klip lain). Butuh `pip install openvino nncf "numpy<2"`. |
| `test_court.py` | Deteksi 14 titik lapangan otomatis (TennisCourtDetector) + homography. Ngeluarin `calibration_corners` yang bisa langsung dipakai `POST /api/v1/analysis/analyze`. Bisa juga ngukur akurasi di dataset court keypoints. |

## Contoh

```
python tools\debug_detect.py "C:\path\video.mp4"

python tools\eval_tracknet.py "C:\path\TrackNet\game1" --max-clips 2 --detectors repo,tracknet --bounce repo,catboost

python tools\test_court.py "C:\path\TrackNet\game1\Clip1"
python tools\test_court.py --dataset datasets\court_keypoints --max-images 50
```

Kebutuhan:
- `eval_tracknet.py --detectors tracknet` : bobot `models/tracknet.pt` (kode model diambil dari `datasets/tracknet/`)
- `eval_tracknet.py --bounce catboost` : `models/ctb_regr_bounce.cbm` + `pip install catboost`
- `test_court.py` : clone `https://github.com/yastrebksv/TennisCourtDetector` di sebelah folder project + bobot court di `models/` (nama file mengandung `court`)

Output (`debug_output/`, `eval_output/`, `court_output/`) jangan di-commit.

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
3. **Kecepatan:** TrackNet di CPU cuma ±0,3 fps. Mode upload masih bisa kalau diproses di background; mode live butuh GPU.
4. **Lisensi:** repo yastrebksv (TrackNet, TennisCourtDetector, model pretrained) nggak punya file lisensi. Perlu dikonfirmasi sebelum dipakai di produk/lomba.
5. Sampel masih kecil (2 klip). Untuk angka laporan, jalankan `--max-clips 0` di beberapa game.
