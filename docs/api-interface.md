# API Mode Video (upload)

Base URL: `/api/v1/analysis`. Mode live (`/api/v1/live/...`) tidak terpengaruh.

## Alur yang disarankan (background job)

```
POST /jobs            (multipart: file, calibration_corners?, game_mode?) -> 202 {job_id, status:"queued"|"processing", ...}
GET  /jobs/{job_id}   (polling tiap 2-5 detik)                  -> {status, progress 0-1, eta_seconds, ...}
GET  /result/{job_id} (setelah status == "done")                -> hasil lengkap (VideoAnalysisResponse)
```

`job_id` == `video_id` hasil akhirnya. Status job disimpan di SQLite `JOB_STORE_PATH` (default
`data/jobs.sqlite3`). Job selesai dapat dipulihkan dari JSON hasil. Job `processing` dengan heartbeat
kedaluwarsa dijadwalkan ulang jika file upload masih tersedia.

Untuk production satu instance, arahkan `JOB_STORE_PATH`, `UPLOAD_DIR`, dan `RESULTS_DIR` ke persistent
disk yang sama. Tanpa persistent disk, restart/deploy dapat menghapus state dan file. SQLite lokal tidak
untuk beberapa instance backend dengan disk terpisah; deployment horizontal/serverless memerlukan database
dan queue bersama.

### `POST /jobs`
Form-data:
- `file` (wajib): `.mp4 .mov .avi .mkv .webm`, maks `MAX_UPLOAD_MB` (default 500 MB)
- `game_mode` (opsional): `singles` (default, dari `VIDEO_GAME_MODE`) atau `doubles`. Menentukan garis samping
  buat IN/OUT: singles 8,23 m, doubles 10,97 m. Nilai lain -> 400. Servis (harus masuk kotak servis) belum
  dibedakan di kedua mode, jadi di mode doubles bola servis yang jatuh di lorong ganda tetap dihitung IN.
- `calibration_corners` (opsional): JSON 4 titik pojok lapangan **singles** dalam pixel,
  urutan kiri-jauh, kanan-jauh, kanan-dekat, kiri-dekat. Contoh `[[528,273],[751,273],[926,678],[352,679]]`.
  Kalau dikirim, ini yang dipakai. Kalau nggak, lapangan **dideteksi otomatis** (court detector,
  5 frame tersebar sepanjang video). Kalau deteksi otomatis gagal atau kamera kelihatan bergerak,
  kalibrasi dianggap **tidak valid** -> koordinat lapangan, IN/OUT, dan kecepatan jadi `null` (lihat di bawah).

Error: `400` format file / corners salah, `413` file terlalu besar.

### `GET /jobs/{job_id}`
```json
{
  "job_id": "74eac7dd-...", "status": "processing", "filename": "rally A.mp4",
  "created_at": "2026-12-03T16:15:20+07:00", "started_at": "...", "finished_at": null,
  "frames_done": 45, "total_frames": 95, "progress": 0.47, "eta_seconds": 210.5,
  "queue_position": null, "error": null, "result_url": null
}
```
- `status`: `queued` -> `processing` -> `done` | `failed`
- `queue_position`: urutan antrian (1 = berikutnya), cuma ada saat `queued`
- `failed`: alasan ada di `error`
- `done`: ambil hasil di `result_url`

### `GET /jobs`
Daftar job sejak server terakhir jalan, terbaru dulu (`?limit=50`).

### `GET /results`
Ringkasan hasil yang tersimpan buat halaman History, terbaru dulu (`?limit=50`):
`video_id, filename, original_filename, created_at, duration_seconds, total_bounces, in_count, out_count,
in_percentage, max_speed_kmh, detector, calibration`.

### `GET /result/{video_id}`
Hasil lengkap. Field yang perlu diperhatikan frontend:
- `bounces[].speed_kmh` = **kecepatan rata-rata bola dari pukulan sampai mantul itu** (km/jam):
  jarak di lapangan dari kaki pemain yang mukul ke titik mantul, dibagi waktu terbang. Ini BUKAN kecepatan
  lepas raket (yang di TV), jadi angkanya lebih kecil dari speed servis/pukulan di siaran.
  `bounces[].hit_frame_idx` = frame pukulan yang dipakai. Speed bisa **`null`** kalau:
  pukulan sebelum mantul nggak ketemu, nggak ada pemain di dekat bola waktu pukulan, bola nggak nyebrang net,
  waktu terbang di luar 0,25-2,5 detik, ada mantul lain di antaranya, atau hasilnya di luar 5-260 km/jam.
  `null` artinya "nggak yakin", tampilkan "-", **jangan** 0. `summary.max_speed_kmh / avg_speed_kmh` dari speed yang ada saja.
- Kalau `pipeline.court_reliable` = `false` (kalibrasi lapangan tidak valid), field ini **`null`**:
  `bounces[].court_coord`, `bounces[].is_in`, `bounces[].distance_to_line_cm`, `bounces[].speed_kmh`,
  `trajectory_sample[].court`, `summary.in_count / out_count / in_percentage`, `max/avg_speed_kmh`.
  Tampilkan "tidak diketahui", **jangan** dianggap OUT / 0. Jumlah bounce & posisi pixel tetap ada.
- `summary.total_shots` saat ini **`null`**. Deteksi pukulan sudah ada (dipakai buat speed), tapi belum cukup akurat
  buat dihitung jumlahnya (di data test masih ada 42 pukulan palsu dari 116).
- `trajectory_sample`: maks 300 titik, diambil merata sepanjang video.
- `pipeline`: info cara hasil dibuat - `detector`, `bounce_method`, `calibration`, `court`, `speed_method`,
  `processing_seconds`, `original_filename`, `created_at`, dan `warnings` (tampilkan ke user kalau ada).
  - `calibration`: `manual_corners` | `auto_court_detector` | `default_perspective` (tebakan -> `court_reliable: false`)
  - `speed_method`: `avg_hit_to_bounce` (default) | `instant_pre_bounce` (cara lama, dipakai otomatis kalau model
    pukulan nggak ada, ada warning-nya) | `null` (kalibrasi nggak valid, nggak ada speed)
  - `speed`: `hits_detected`, `hits_paired`, `hits_with_player`, `bounces_with_speed`, dan `rejected_<alasan>`
    (berapa mantul yang speed-nya dibuang dan kenapa)
  - `game_mode`: `singles` | `doubles`, garis samping yang dipakai IN/OUT
  - `court`: `corners` (4 pojok singles yang dipakai, bisa buat gambar overlay lapangan di frontend),
    plus `frames_ok`, `frames_tried`, `jitter_px`, `reproj_err_px` kalau hasil deteksi otomatis
  - `frames_with_ball`: jumlah frame yang bolanya benar-benar terdeteksi (`gap_fill: none` = nggak ada posisi tebakan)
  - Waktu: `fps` = frame rate **video sumber**; `processing_fps` = kecepatan **proses**;
    `processing_to_video_ratio` = waktu proses dibagi durasi video (misal 95.3 = 95x lebih lama dari videonya)
  - `timings_s`: waktu per tahap dalam detik - `court_calibration`, `model_load`, `ball_detection`,
    `video_decode_other`, `bounce_detection`, `hit_speed`, `postprocess` (simpan JSON nggak termasuk)
  - `timestamp_resolution_s`: 1/fps. Timestamp bounce akurat +-1 frame; pakai `frame_idx` buat nyocokin ke video

## Endpoint lama
`POST /analyze` tetap ada: upload lalu **menunggu** sampai selesai dan langsung balikin hasil.
Server tetap responsif selama proses, tapi request-nya sendiri bisa lama banget (TrackNet di CPU
+-2,4 menit per detik video), jadi buat frontend pakai `/jobs`.

## Setting terkait (`.env`)
```
VIDEO_DETECTOR=tracknet        # atau yolo
VIDEO_BOUNCE=catboost          # atau repo
TRACKNET_WEIGHTS=models/tracknet.pt
CATBOOST_BOUNCE_MODEL=models/ctb_bounce_split_train.cbm
CATBOOST_BOUNCE_THRESHOLD=0.35
CATBOOST_BOUNCE_FALLBACK_MODEL=models/ctb_regr_bounce.cbm
CATBOOST_BOUNCE_FALLBACK_THRESHOLD=0.45
VIDEO_SPEED_METHOD=avg_hit_to_bounce        # atau instant_pre_bounce (cara lama)
VIDEO_HIT_MODEL=models/ctb_hit_split_train.cbm   # buat: tools/train_bounce_catboost.py --event hit
VIDEO_HIT_THRESHOLD=0.15
VIDEO_PERSON_IMGSZ=640                      # 1280 = pemain jauh lebih kedeteksi, lebih lambat
TORCH_DEVICE=auto              # auto | cpu | cuda
TRACKNET_BACKEND=torch         # torch | openvino | openvino_int8  (pilih pakai tools/bench_tracknet.py)
OPENVINO_PRECISION=f32         # f32 | bf16 (bf16 cuma di CPU yang dukung)
TRACKNET_INT8_MODEL=models/tracknet_ov_int8.xml
MAX_UPLOAD_MB=500
KEEP_UPLOADS=false             # true = file video nggak dihapus setelah diproses
VIDEO_JOB_WORKERS=1
VIDEO_COURT_AUTO=true          # deteksi lapangan otomatis kalau calibration_corners nggak dikirim
VIDEO_GAME_MODE=singles        # default game_mode kalau field form nggak dikirim (singles | doubles)
COURT_WEIGHTS=models/court_model.pt
VIDEO_COURT_SAMPLES=5
VIDEO_COURT_MAX_JITTER_PX=15
```
Video diproses satu per satu (antrian), karena prosesnya berat di CPU dan modelnya dipakai bareng.
