# Laporan 06 — Review Progres Backend & Audit Hasil Upload `test-up-01.mp4`

Tanggal: **10 Desember 2026**  
Snapshot branch: `development` (commit `6ea3da9`, pasca-merge PR #17 `feat/models-refactor-analysis`)  
Bukti run terbaru yang diperiksa: [`eceaf779-61b2-4172-a07b-6be3bf51d434.json`](../../data/results/eceaf779-61b2-4172-a07b-6be3bf51d434.json) pada video [`test-up-01.mp4`](../../data/uploads/test-up-01.mp4)

Dokumen ini melengkapi [laporan 03](03-uji-video-hp-test-up-01.md) dan [laporan 05](05-model-analisis-bersama.md) dengan hasil audit run frontend→backend terbaru serta checklist perbaikan yang siap dikerjakan.

**Pembaruan setelah snapshot:** upload kini menerima frame portrait dan landscape pada preprocessing detector bola serta court. Frame portrait diputar ke orientasi landscape, di-fit tanpa distorsi, lalu koordinat deteksi dipetakan kembali ke frame asli. Perubahan ini belum divalidasi dengan video portrait berlabel; angka akurasi dan bounce pada laporan ini tetap merupakan hasil run sebelum perubahan.

---

## 1. Posisi Implementasi Backend Saat Ini

- **Engine bersama (`AnalysisEngine`):** Upload dan live sudah menggunakan [engine.py](../../app/services/analysis/engine.py) bersama dengan pipeline detektor TrackNet (`models/tracknet.pt`), deteksi bounce & hit CatBoost (`models/ctb_bounce_split_train.cbm`, `models/ctb_hit_split_train.cbm`), detektor court (`models/court_model.pt`), serta estimasi kecepatan `avg_hit_to_bounce`.
- **Job asinkron & persistensi:** [job_service.py](../../app/services/job_service.py) menyimpan metadata dan status job di SQLite (`data/jobs.sqlite3`) serta mendukung pemulihan hasil JSON tersimpan.
- **Pemeriksaan unit test (`python -m unittest discover -s tests -v`):**
  - **47 test lulus, 1 error.**
  - **Test gagal:** `test_capture_released_when_detector_fails` di [tests/test_video_upload.py](../../tests/test_video_upload.py#L166) menghasilkan `AttributeError: module 'app.services.video_service' has no attribute 'cv2'`, karena implementasi adapter upload dipindah ke [app/services/adapters/upload/service.py](../../app/services/adapters/upload/service.py) sedangkan [app/services/video_service.py](../../app/services/video_service.py) sekarang hanya berisi *compatibility re-export*.

---

## 2. Audit Hasil Uji Terbaru (`test-up-01.mp4`)

### A. Data Pengamatan

| Parameter | Nilai Tercatat |
| --- | --- |
| Video input | `test-up-01.mp4`, resolusi `576 × 1024` (portrait setelah `CAP_PROP_ORIENTATION_AUTO`), `29.52 FPS`, `61 frame` (`2.07 detik`), ukuran `292 KB` |
| Mode permainan | `doubles` (Ganda) |
| Kalibrasi lapangan | `default_perspective`, `court_reliable: false`, `skipped: "portrait_video_auto_calibration_disabled"` |
| Deteksi bola (`TrackNet`) | `28 / 61` frame memiliki deteksi (`max_missing_frames: 5.0`) |
| Deteksi pantulan (`CatBoost`) | `features_evaluated: 11.0`, `candidate_count: 0`, `max_score: 0.0036` (ambang `0.35`) |
| Keluaran ringkasan | `total_bounces: 0`, `in_count / out_count / speed_kmh: null` |
| Waktu proses (CPU) | `213.6 detik` (`0.29 FPS`, rasio `103.3×` durasi video); `208.65 detik` habis di `ball_detection` |

### B. Evaluasi: Mana yang Sudah Benar vs Masih Kurang Akurat

1. **Yang sudah benar (Pengaman kejujuran hasil):**
   - Pipeline tidak memaksakan angka `IN/OUT` dan `speed_kmh` ketika `court_reliable` bernilai `false` (seluruh field metrik bernilai `null` dengan alasan eksplisit `court_calibration_unavailable` dan `warnings` informatif).
   - `game_mode: "doubles"` dari frontend diterima dengan benar.

2. **Akar masalah yang membuat hasil kosong & tidak akurat pada `test-up-01.mp4`:**
   - **Orientasi portrait & sudut frame terpotong:** Dari inspeksi frame video (`frame 15` dan `frame 47`), **pojok baseline kiri-dekat berada di luar frame (terpotong)**. Selain itu, model `court_model.pt` dilatih untuk frame landscape 16:9, sehingga auto-kalibrasi dilewati.
   - **TrackNet mendistorsi video portrait (`tracknet_detector.py`):** Frame `576 × 1024` langsung di-resize ke `640 × 360` (`16:9`), membuat bola tenis yang sudah kecil/kabur akibat kompresi WhatsApp menyusut vertikal menjadi gepeng dan sering hilang di tengah lintasan.
   - **False positive benda diam pada TrackNet:** Pada `trajectory_sample` di `eceaf779-61b2-4172-a07b-6be3bf51d434.json`, pada rentang **frame 36–49** (ketika pantulan terjadi), deteksi justru terkunci pada titik diam di area atas/pagar sekitar piksel `(487–508, 231–240)` selama beberapa frame berurutan, ditambah loncatan titik di tepi bawah (`y ≈ 658–758`).
   - **CatBoost bounce tidak mendapat kurva V-shape:** Karena deteksi bola di sekitar pantulan putus-putus dan terseret ke titik diam (`y` rata di `231–240`), `CatBoostBounceDetector` hanya dapat mengevaluasi `11` window fitur yang bukan lintasan pantulan asli, sehingga skor mentok di `0.0036`.
   - **Bottleneck performa CPU:** Backend default masih memakai `TRACKNET_BACKEND=torch` pada CPU (~`208.65 detik` untuk 61 frame).

---

## 3. Rencana Pekerjaan Perbaikan Backend

### Prioritas Tinggi (P1 — Perbaikan Regresi, Akurasi Input HP, & Validasi)

- [ ] **BE-01 — Perbaiki test regresi yang gagal**
  - **Target:** [tests/test_video_upload.py](../../tests/test_video_upload.py#L166)
  - **Detail:** Ubah target `patch.object` `VideoCapture` dari `app.services.video_service` ke `app.services.adapters.upload.service` agar seluruh `48/48` unit test lulus kembali.

- [ ] **BE-02 — Penanganan aspect-ratio / portrait pada `TrackNetBallDetector`**
  - **Target:** [app/vision/tracknet_detector.py](../../app/vision/tracknet_detector.py), [app/vision/court_detector.py](../../app/vision/court_detector.py)
  - **Status:** Preprocessing portrait sudah diimplementasikan: frame diputar dan di-fit tanpa distorsi, dengan pemetaan koordinat balik. Validasi akurasi pada video portrait dan regresi split landscape masih diperlukan.

- [ ] **BE-03 — Filter deteksi palsu pada objek diam (*stationary suppression*)**
  - **Target:** [app/vision/ball_tracker.py](../../app/vision/ball_tracker.py) / [app/services/analysis/engine.py](../../app/services/analysis/engine.py)
  - **Detail:** Deteksi objek yang koordinat pikselnya stagnan (misal berpindah < beberapa piksel selama `N` frame berturut-turut di area latar/pagar) agar tidak dihitung sebagai lintasan bola aktif dan tidak mengacaukan window fitur CatBoost.

- [ ] **BE-04 — Uji ulang dengan skenario kalibrasi manual & video HP portrait/landscape**
  - **Target:** [app/api/analysis.py](../../app/api/analysis.py), [app/vision/court.py](../../app/vision/court.py)
  - **Detail:** Uji endpoint `/api/v1/analysis/jobs` pada video uji baru berformat **portrait dan landscape** dengan empat titik acuan terlihat utuh. Kalibrasi manual hanya dapat dipakai bila titik lapangan berada di dalam frame. Pastikan penolakan titik degenerat (titik duplikat/kolinear/homografi singular) konsisten di upload dan live.

### Prioritas Menengah (P2 — Performa CPU & Konsistensi Jalur Live)

- [ ] **BE-05 — Benchmark & aktifkan akselerasi OpenVINO di CPU**
  - **Target:** `.env`, [app/core/config.py](../../app/core/config.py), [app/vision/tracknet_detector.py](../../app/vision/tracknet_detector.py)
  - **Detail:** Jalankan benchmark OpenVINO (`fp32` / `int8`) pada mesin target Intel Core i3 untuk melihat selisih waktu inferensi terhadap `208.65 detik` PyTorch CPU serta memverifikasi tidak ada penurunan akurasi deteksi bola.

- [ ] **BE-06 — Selesaikan task stabilisasi live yang masih terbuka**
  - **Target:** [tasks/02-stabilisasi-backend.md](../02-stabilisasi-backend.md) (B01, B02, B03, B05, B08)
  - **Detail:** Hilangkan fallback angka random pada jalur live, batasi ekstrapolasi prediksi titik saat deteksi hilang (`BallTracker`), dan pisahkan timestamp capture client dari timestamp server.
