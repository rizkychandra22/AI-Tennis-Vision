# Laporan Evaluasi Kecepatan Pukulan ke Pantulan (M04)

Tanggal: **7 Desember 2026**  
Penyusun: **Prima Pratama** (jalur video rekaman/upload)  
Ruang lingkup: metode kecepatan baru jalur upload, diuji pada split uji TrackNet (game2 dan game5; 23 klip, 112 pantulan berlabel). Dataset TrackNet **tidak** memiliki kecepatan terukur, sehingga laporan ini mengukur konsistensi pipeline terhadap ORACLE (metode yang sama dengan masukan dari label), bukan akurasi terhadap kecepatan sebenarnya. Kriteria M04 "bandingkan dengan referensi terukur" belum terpenuhi dan menunggu D05.

## Ringkasan

- **Besaran yang dilaporkan:** kecepatan rata-rata bola dari pukulan sampai pantulan, diukur di bidang lapangan. Ini bukan kecepatan lepas raket yang ditampilkan radar siaran TV, sehingga nilainya lebih kecil dari angka TV.
- **Cakupan:** pipeline memberi kecepatan pada **71 dari 101** pantulan yang memiliki kecepatan ORACLE (**70,3%**).
- **Kesesuaian dengan ORACLE:** median selisih **1,9%** (2,3 km/jam). Sebanyak 62 dari 71 berselisih ≤10%, dan 5 dari 71 berselisih >25%.
- **Penyebab selisih besar:** kelima selisih >25% terjadi karena frame pukulan yang dipilih lebih lambat dari label. Akibatnya waktu terbang terlalu pendek dan kecepatan terlalu tinggi (+28% sampai +101%).
- **Kecepatan pada pantulan palsu:** 5 kecepatan muncul pada pantulan yang tidak ada di label.
- **Pilihan titik awal:** titik awal dari kaki pemain dipakai karena proyeksi posisi bola di udara bias sistematis. Bila titik awal memakai proyeksi bola, kecepatan pukulan pemain dekat selalu lebih rendah (32 dari 32 kasus) dan pukulan pemain jauh umumnya lebih tinggi (42 dari 55 kasus).
- **Ukuran YOLO orang:** 640 sudah cukup. Hasil 1280 praktis sama, sehingga default `VIDEO_PERSON_IMGSZ=640`.

## Definisi dan metode

Kecepatan = jarak di bidang lapangan dari **kaki pemain yang memukul** ke **titik pantulan**, dibagi waktu terbang `(frame_pantulan − frame_pukulan) / fps`, dalam km/jam. Implementasi ada di [`app/vision/hit_speed.py`](../../app/vision/hit_speed.py) dan dipakai bersama oleh [`video_service.py`](../../app/services/video_service.py) dan [`tools/eval_speed.py`](../../tools/eval_speed.py).

Titik awal sengaja tidak memakai posisi bola. Saat dipukul, bola berada sekitar 1–3 m di atas tanah, sedangkan homografi hanya berlaku untuk titik di bidang tanah. Kaki pemain (tengah-bawah kotak deteksi orang YOLO COCO kelas 0) berada di tanah.

Kecepatan bernilai `null` bila salah satu syarat berikut gagal:

1. Ada pukulan setelah pantulan sebelumnya dengan waktu terbang 0,25–2,5 detik. Pantulan kedua sebelum bola dipukul balik tidak mendapat kecepatan.
2. Ada pemain di dekat bola pada salah satu frame dalam jendela ±2 frame dari pukulan. Kotak orang diperluas seukuran jangkauan raket, dihitung dari tinggi kotak. Bila pukulan terbaru tidak memiliki pemain di dekatnya, pukulan sebelumnya yang masih memenuhi syarat 1 dicoba.
3. Bola menyeberang net: kaki pemain dan titik pantulan berada di sisi lapangan yang berbeda (tanda koordinat x berbeda).
4. Hasilnya berada dalam rentang `VIDEO_SPEED_MIN_KMH`–`VIDEO_SPEED_MAX_KMH` (5–260 km/jam).

Bila model pukulan tidak ada atau deteksi orang gagal, jalur upload kembali ke metode lama `instant_pre_bounce` dan menambahkan peringatan. IN/OUT tetap dihasilkan. Kalibrasi lapangan yang tidak valid menghasilkan `speed_method: null` dan tanpa kecepatan.

## Deteksi pukulan

Model CatBoost pukulan (status 1) dilatih dengan fitur dan grid yang sama dengan model pantulan, **hanya pada game split train** (game1, 3, 6, 7, 8, 9, 10). Threshold 0,15 dipilih pada game4 (validation) dari sapuan 0,05–0,70. Hasil pada split uji (toleransi ±2 frame, 116 pukulan berlabel):

| Posisi bola | Precision | Recall | F1 | Benar | Salah |
| --- | ---: | ---: | ---: | ---: | ---: |
| Label (ORACLE) | 92,2% | 81,0% | 86,2% | 94/116 | 8 |
| TrackNet | 68,2% | 77,6% | 72,6% | 90/116 | 42 |

Dari 42 pukulan palsu pada posisi TrackNet, tidak ada yang jatuh pada momen pantulan. Pada threshold 0,45, ORACLE mencapai precision 98,6% dengan recall 60,3%. Pukulan palsu menjadi alasan syarat 2: pukulan tanpa pemain di dekat bola dilewati.

Perintah: `python tools\train_bounce_catboost.py <dataset> --event hit --tune-threshold`. Model `models/ctb_hit_split_train.cbm`, SHA-256 `e247135e…`.

## Data dan cara uji

| Item | Nilai |
| --- | --- |
| Data | Split uji TrackNet: game2 dan game5, 23 klip, 4.186 frame, 30 fps, 112 pantulan dan 116 pukulan berlabel |
| Kode | `development` eece08c + perubahan kecepatan pada laporan ini |
| Posisi bola | `eval_output/frames_tracknet.csv` dari [`eval_tracknet.py`](../../tools/eval_tracknet.py) `--tracker none`, backend `openvino` (sama dengan [laporan 02](02-evaluasi-deteksi-bola-dan-pantulan.md)) |
| Pukulan | `ctb_hit_split_train.cbm` threshold 0,15 (SHA-256 `e247135e…`) |
| Pantulan | `ctb_bounce_split_train.cbm` threshold 0,35, model yang dilatih ulang tanpa data uji. Saat laporan ini dibuat model tersebut **bukan** default app; perubahan default lokal berikutnya dicatat pada [laporan 05](05-model-analisis-bersama.md) |
| Lapangan | `CourtDetector` pada 5 frame tersebar per klip, aturan terima/tolak sama dengan app |
| Orang | `yolov8n.pt`, confidence 0,3, ukuran 640 dan 1280, hanya pada frame pukulan |
| Mesin | Laptop pengembang (CPU) |

```
python tools\eval_speed.py C:\path\ke\Dataset --split test --track-csv eval_output\frames_tracknet.csv
```

ORACLE memakai pukulan, pantulan, dan posisi bola dari label. Deteksi lapangan dan orangnya sama dengan pipeline. Pantulan pipeline dicocokkan dengan label dalam ±2 frame.

## Hasil

Lapangan terdeteksi pada 23 dari 23 klip.

| Metrik | YOLO 640 | YOLO 1280 |
| --- | ---: | ---: |
| Pantulan label dengan kecepatan ORACLE | 101/112 | 102/112 |
| Pemain ketemu pada pukulan label, sisi dekat / jauh | 45/46 · 57/58 | 45/46 · 58/58 |
| Pantulan pipeline dengan kecepatan | 78/111 | 77/111 |
| Cakupan terhadap ORACLE | 71/101 (70,3%) | 70/102 (68,6%) |
| Pukulan pipeline = pukulan label (±3 frame) | 90,1% | 90,0% |
| Selisih absolut, median | 2,3 km/jam (1,9%) | 2,0 km/jam (1,6%) |
| Selisih absolut, persentil 90 | 14,9% | 15,4% |
| Selisih ≤10% / >25% | 62 / 5 | 59 / 4 |
| Kecepatan pada pantulan palsu | 5 | 5 |
| Kecepatan saat ORACLE `null` | 2 | 2 |
| Sebaran ORACLE (p10 / median / p90 / maks) | 73,2 / 116,9 / 186,0 / 217,7 | 71,4 / 116,5 / 186,1 / 216,8 |
| Sebaran pipeline (p10 / median / p90 / maks) | 82,3 / 116,9 / 180,0 / 217,6 | 83,2 / 116,7 / 179,8 / 216,8 |

Alasan ORACLE `null` (640): tidak ada pasangan pukulan 8, tidak ada pemain 2, tidak menyeberang net 1.

### Selisih besar: pukulan terpilih terlambat

| Klip | Pukulan label | Pukulan pipeline | ORACLE | Pipeline | Selisih |
| --- | ---: | ---: | ---: | ---: | ---: |
| game5/Clip7 | 57 | 74 | 66,1 | 133,0 | +101% |
| game2/Clip7 | 29 | 39 | 73,2 | 122,3 | +67% |
| game5/Clip4 | 154 | 160 | 116,0 | 166,2 | +43% |
| game5/Clip15 | 41 | 48 | 70,2 | 94,3 | +34% |
| game5/Clip9 | 41 | 46 | 80,7 | 103,4 | +28% |

Model pukulan kadang menembak beberapa kali di sekitar satu pukulan, misalnya [29, 35, 39] untuk pukulan label 29. Kadang model hanya mendeteksi frame yang terlambat, misalnya 46 untuk label 41. Pada label, dua pukulan berbeda selalu berjarak minimal 18 frame.

Dua perbaikan diuji offline dengan posisi TrackNet. Keduanya **tidak** dipakai:

- **Mencari titik balik arah lintasan sebelum pukulan.** Hasilnya lebih buruk: pukulan tepat (±1 frame) turun dari 76/102 menjadi 64–73/102. Di gambar, arah bola tidak berbalik bersih karena perspektif dan bola tertutup pemain.
- **Menggabungkan pukulan yang berjarak ≤6–12 frame lalu mengambil yang paling awal.** Perbaikannya hanya 60→62 dari 75, sementara pukulan yang terlalu awal bertambah.

Kedua percobaan memakai data uji. Aturan yang dipilih dari data uji akan membuat angka uji tidak jujur, sehingga perbaikan berikutnya harus disetel pada game4 terlebih dahulu.

### Cakupan yang hilang

Dari 30 pantulan yang memiliki kecepatan ORACLE tetapi tidak mendapat kecepatan pipeline:

| Penyebab | Jumlah |
| --- | ---: |
| Pantulan tidak terdeteksi | 17 |
| Tidak ada pasangan pukulan (pukulan terlewat, atau ada pantulan palsu di antaranya) | 10 |
| Tidak ada pemain di dekat bola | 2 |
| Tidak menyeberang net | 1 |

Cakupan terutama dibatasi oleh deteksi pantulan dan pukulan, bukan oleh deteksi orang.

### Titik awal kaki vs posisi bola

Pada ORACLE, kecepatan dengan titik awal dari proyeksi posisi bola berbeda dengan median 22,2 km/jam dari versi kaki (persentil 90: 35,5; n=87). Arahnya mengikuti geometri. Proyeksi bola di udara jatuh lebih jauh dari kamera daripada posisi sebenarnya, sehingga:

| Pemukul | n | Bola > kaki | Bola < kaki | Median beda |
| --- | ---: | ---: | ---: | ---: |
| Sisi jauh | 55 | 42 | 13 | +21,1 km/jam |
| Sisi dekat | 32 | 0 | 32 | −16,2 km/jam |

Sisi ditentukan dari posisi bola label pada frame pukulan (y < 360 px = jauh).

## Kewajaran nilai

Tidak ada kecepatan terukur di dataset, sehingga nilai hanya dapat dibandingkan secara kasar dengan statistik publik:

- Rata-rata kecepatan forehand ATP sekitar 75 mph (≈121 km/jam), [ATP Tour](https://www.atptour.com/en/news/forehand). Nilai ini adalah kecepatan setelah lepas raket.
- Bola melambat sepanjang lintasan. Pada analisis servis Sampras, servis yang lepas raket sekitar 120 mph tinggal sekitar 87 mph sebelum memantul, [Tennisplayer.net](https://media.tennisplayer.net/members/mystheavyball/john_yandell/ball_speed_pro_tennis/ball_speed_pro_tennis_page1.html).

Median kecepatan ORACLE 117 km/jam (campuran servis dan groundstroke) berada pada rentang yang masuk akal secara kasar. Nilai tertinggi 205–218 km/jam berasal dari waktu terbang 8–10 frame (servis). Dengan resolusi 30 fps, selisih satu frame sudah mengubah hasil sekitar 10–12%, sehingga nilai tertinggi kemungkinan sedikit berlebih. Sebanyak 17 dari 101 pantulan ORACLE memiliki waktu terbang ≤12 frame.

## Keterbatasan

1. **Belum ada referensi kecepatan terukur.** Angka di atas adalah konsistensi terhadap ORACLE, bukan akurasi (D05).
2. **Resolusi waktu 1 frame.** Pada 30 fps, waktu terbang pendek seperti servis memiliki ketidakpastian ±10–12%. Video 60 fps mengurangi separuhnya.
3. **Jarak di bidang tanah.** Lintasan 3D bola sedikit lebih panjang, sehingga nilai cenderung sedikit lebih rendah dari rata-rata kecepatan 3D.
4. **Pemilihan pemukul.** Pemukul adalah orang terdekat ke bola. Pada ganda, pemain net yang dekat lintasan dapat terpilih.
5. **Status historis model pantulan.** Pada waktu evaluasi ini, default app masih model pretrained yang terpapar data uji. Default lokal kini menunjuk model train-only; detail pilihan dan artifact ada pada [laporan 05](05-model-analisis-bersama.md).
6. **Bobot model tidak masuk git.** `models/ctb_hit_split_train.cbm` harus disalin ke `models/` di server. Tanpa file itu, upload memakai metode lama dengan peringatan.
7. **Video kamera HP belum teruji.** [Laporan 03](03-uji-video-hp-test-up-01.md) menunjukkan lapangan belum terdeteksi pada video potret WhatsApp.

## Rekomendasi

1. Frontend memberi label "Kecepatan rata-rata (pukulan → pantulan)" dan menampilkan `null` sebagai "–", bukan 0.
2. Salin `models/ctb_hit_split_train.cbm` ke server dan cek `pipeline.speed_method` = `avg_hit_to_bounce` pada hasil pertama.
3. Perbaiki pemilihan frame pukulan dan waktu sub-frame (perpotongan lintasan sebelum dan sesudah pantulan). Setel di game4, lalu ukur ulang di split uji.
4. Siapkan referensi terukur (D05), misalnya radar atau video 60 fps dengan jarak yang diketahui.
5. Sarankan perekaman 60 fps bila kecepatan servis penting.
6. Putuskan model pantulan default app: model dilatih ulang (threshold 0,35) atau tetap pretrained.

## Reproduksi

```
python -m unittest discover -s tests
python tools\train_bounce_catboost.py <Dataset> <game1> --event hit --tune-threshold
python tools\eval_speed.py <Dataset> --split test --track-csv eval_output\frames_tracknet.csv
```

Hasil: `eval_output/speed/summary.json` dan `eval_output/speed/pairs.csv` (tidak masuk git).
