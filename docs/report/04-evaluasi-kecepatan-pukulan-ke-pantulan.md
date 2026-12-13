# Laporan Evaluasi Kecepatan Pukulan ke Pantulan (M04)

Tanggal: **7 Desember 2026**, revisi **8 Desember 2026** (urutan pemilihan pukulan), **9 Desember 2026** (percobaan fallback net), dan **13 Desember 2026** (verifikasi pada `AnalysisEngine`)  
Penyusun: **Prima Pratama** (jalur video rekaman/upload)  
Ruang lingkup: metode kecepatan jalur upload. Aturan dipilih pada game4 (validation), lalu dilaporkan pada split uji TrackNet (game2 dan game5; 23 klip, 112 pantulan berlabel). Dataset TrackNet **tidak** memiliki kecepatan terukur, sehingga laporan ini mengukur konsistensi pipeline terhadap ORACLE (metode yang sama dengan masukan dari label), bukan akurasi terhadap kecepatan sebenarnya. Kriteria M04 "bandingkan dengan referensi terukur" belum terpenuhi dan menunggu D05.

## Ringkasan

- **Besaran yang dilaporkan:** kecepatan rata-rata bola dari pukulan sampai pantulan, diukur di bidang lapangan. Ini bukan kecepatan lepas raket yang ditampilkan radar siaran TV, sehingga nilainya lebih kecil dari angka TV.
- **Cakupan (split uji):** pipeline memberi kecepatan pada **69 dari 101** pantulan yang memiliki kecepatan ORACLE (**68,3%**).
- **Kesesuaian dengan ORACLE:** median selisih **1,1%** (1,7 km/jam), persentil 90 sebesar **9,9%**. Sebanyak 62 dari 69 berselisih ≤10%, dan 5 dari 69 berselisih >25%.
- **Penyebab selisih besar:** semua selisih >25% berasal dari frame pukulan yang terlambat. Pada 4 dari 5 kasus, model pukulan tidak mendeteksi pukulan aslinya sama sekali.
- **Kecepatan pada pantulan palsu:** 5 kecepatan muncul pada pantulan yang tidak ada di label.
- **Revisi 8 Desember:** kandidat pukulan dicoba dari skor model tertinggi, bukan dari yang paling baru. Aturan ini dipilih pada game4 dengan kriteria yang ditetapkan sebelum evaluasi. Pada game4, selisih >25% turun dari 4 menjadi 2 dengan cakupan tetap. Pada split uji, median selisih turun dari 1,9% menjadi 1,1% dan persentil 90 turun dari 14,9% menjadi 9,9%, tetapi cakupan turun 2 pantulan.
- **Percobaan 9 Desember tidak dipakai:** mencoba kandidat pukulan berikutnya bila kandidat pertama tidak menyeberang net. Di game4, satu-satunya pantulan yang terselamatkan justru mendapat angka salah (−31%), sehingga `null` dipertahankan.
- **Pilihan titik awal:** titik awal dari kaki pemain dipakai karena proyeksi posisi bola di udara bias sistematis. Bila titik awal memakai proyeksi bola, kecepatan pukulan pemain dekat selalu lebih rendah (32 dari 32 kasus) dan pukulan pemain jauh umumnya lebih tinggi (42 dari 55 kasus).
- **Ukuran YOLO orang:** 640 sudah cukup. Pada evaluasi 7 Desember, hasil 1280 praktis sama, sehingga default `VIDEO_PERSON_IMGSZ=640`.

## Definisi dan metode

Kecepatan = jarak di bidang lapangan dari **kaki pemain yang memukul** ke **titik pantulan**, dibagi waktu terbang `(frame_pantulan − frame_pukulan) / fps`, dalam km/jam. Implementasi ada di [`app/vision/hit_speed.py`](../../app/vision/hit_speed.py) dan dipakai bersama oleh [`AnalysisEngine`](../../app/services/analysis/engine.py) (upload dan live) dan [`tools/eval_speed.py`](../../tools/eval_speed.py).

Titik awal sengaja tidak memakai posisi bola. Saat dipukul, bola berada sekitar 1–3 m di atas tanah, sedangkan homografi hanya berlaku untuk titik di bidang tanah. Kaki pemain (tengah-bawah kotak deteksi orang YOLO COCO kelas 0) berada di tanah.

Kecepatan bernilai `null` bila salah satu syarat berikut gagal:

1. Ada pukulan setelah pantulan sebelumnya dengan waktu terbang 0,25–2,5 detik. Pantulan kedua sebelum bola dipukul balik tidak mendapat kecepatan.
2. Ada pemain di dekat bola pada salah satu frame dalam jendela ±2 frame dari pukulan. Kotak orang diperluas seukuran jangkauan raket, dihitung dari tinggi kotak. Kandidat dicoba mulai dari skor model pukulan tertinggi. Kandidat tanpa pemain di dekat bola dilewati.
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
| Data uji | Split uji TrackNet: game2 dan game5, 23 klip, 4.186 frame, 30 fps, 112 pantulan dan 116 pukulan berlabel |
| Data pemilihan aturan | Game4 (validation): 7 klip, 2.238 frame. Lapangan gagal di game4/Clip6 (pergeseran pojok 22,97 px > batas 15 px), sehingga 6 klip dipakai |
| Kode | Diukur pada `main` 78fc7ba (PR #14 dan #15), lalu diulang pada `development` 59c4685 dengan `AnalysisEngine` + urutan skor (branch `feat/engine-hit-order`); hasil per pantulan identik |
| Posisi bola | `--tracker none` dari [`eval_tracknet.py`](../../tools/eval_tracknet.py). Uji: `eval_output/frames_tracknet.csv`, backend `openvino` (sama dengan [laporan 02](02-evaluasi-deteksi-bola-dan-pantulan.md)). Game4: `eval_output/val/frames_tracknet.csv`, backend `openvino_int8` (F1 bola 96,6%) |
| Pukulan | `ctb_hit_split_train.cbm` threshold 0,15 (SHA-256 `e247135e…`) |
| Pantulan | `ctb_bounce_split_train.cbm` threshold 0,35, model yang dilatih ulang tanpa data uji. Pengukuran awal memakai artifact SHA-256 `2473fe0e…`; artifact di repo (`fad66041…`, [laporan 05](05-model-analisis-bersama.md)) memberi hasil per pantulan yang identik pada split uji. Saat laporan ini dibuat model tersebut **bukan** default app; perubahan default lokal berikutnya dicatat pada [laporan 05](05-model-analisis-bersama.md) |
| Lapangan | `CourtDetector` pada 5 frame tersebar per klip, aturan terima/tolak sama dengan app |
| Orang | `yolov8n.pt`, confidence 0,3, ukuran 640, hanya pada frame pukulan |
| Urutan kandidat pukulan | `score` (skor tertinggi dulu, dipakai app) dan `newest` (paling baru dulu, aturan awal), dihitung dalam satu kali jalan |
| Mesin | Laptop pengembang (CPU) |

```
python tools\eval_speed.py C:\path\ke\Dataset --split validation --track-csv eval_output\val\frames_tracknet.csv --out eval_output\speed_val
python tools\eval_speed.py C:\path\ke\Dataset --split test --track-csv eval_output\frames_tracknet.csv --out eval_output\speed_test
```

ORACLE memakai pukulan, pantulan, dan posisi bola dari label. Deteksi lapangan dan orangnya sama dengan pipeline. Pantulan pipeline dicocokkan dengan label dalam ±2 frame.

## Hasil pada split uji

Lapangan terdeteksi pada 23 dari 23 klip. Kolom `score` adalah aturan yang dipakai app.

| Metrik | `score` | `newest` (awal) |
| --- | ---: | ---: |
| Pantulan label dengan kecepatan ORACLE | 101/112 | 101/112 |
| Pemain ketemu pada pukulan label, sisi dekat / jauh | 45/46 · 57/58 | 45/46 · 57/58 |
| Pantulan pipeline dengan kecepatan | 76/111 | 78/111 |
| Cakupan terhadap ORACLE | 69/101 (68,3%) | 71/101 (70,3%) |
| Pukulan pipeline = pukulan label (±3 frame) | 92,8% | 90,1% |
| Selisih absolut, median | 1,7 km/jam (1,1%) | 2,3 km/jam (1,9%) |
| Selisih absolut, persentil 90 | 9,9% | 14,9% |
| Selisih ≤10% / >25% | 62 / 5 | 62 / 5 |
| Kecepatan pada pantulan palsu | 5 | 5 |
| Kecepatan saat ORACLE `null` | 2 | 2 |
| Sebaran ORACLE (p10 / median / p90 / maks) | 73,2 / 116,9 / 186,0 / 217,7 | sama |
| Sebaran pipeline (p10 / median / p90 / maks) | 84,3 / 114,2 / 187,2 / 217,6 | 82,3 / 116,9 / 180,0 / 217,6 |

Alasan ORACLE `null`: tidak ada pasangan pukulan 8, tidak ada pemain 2, tidak menyeberang net 1.

### Selisih besar: pukulan terlambat

| Klip | Pukulan label | Pukulan `score` | ORACLE | `score` | `newest` |
| --- | ---: | ---: | ---: | ---: | ---: |
| game5/Clip7 | 57 | 74 | 66,1 | 133,0 (+101%) | 133,0 |
| game5/Clip4 | 154 | 160 | 116,0 | 166,2 (+43%) | 166,2 |
| game5/Clip15 | 41 | 48 | 70,2 | 94,3 (+34%) | 94,3 |
| game2/Clip7 | 29 | 35 | 73,2 | 96,4 (+32%) | 122,3 (+67%) |
| game5/Clip9 | 41 | 46 | 80,7 | 103,4 (+28%) | 103,4 |

Model pukulan kadang menembak beberapa kali di sekitar satu pukulan, misalnya [29, 35, 39] untuk pukulan label 29. Detektor hanya menggabungkan kandidat yang frame-nya persis berurutan. Kadang model hanya mendeteksi frame yang terlambat, misalnya 46 untuk label 41. Kasus kedua tidak dapat diperbaiki dengan urutan kandidat. Pada label, dua pukulan berbeda selalu berjarak minimal 18 frame.

### Cakupan yang hilang

Dari 32 pantulan yang memiliki kecepatan ORACLE tetapi tidak mendapat kecepatan pipeline (`score`):

| Penyebab | Jumlah |
| --- | ---: |
| Pantulan tidak terdeteksi | 17 |
| Tidak ada pasangan pukulan (pukulan terlewat, atau ada pantulan palsu di antaranya) | 10 |
| Tidak menyeberang net | 3 |
| Tidak ada pemain di dekat bola | 2 |

Cakupan terutama dibatasi oleh deteksi pantulan dan pukulan, bukan oleh deteksi orang. Dua kasus "tidak menyeberang net" yang baru pada `score` (game5/Clip10 dan game5/Clip12) terjadi karena pukulan berskor tertinggi adalah pukulan lawan dari sebelum pantulan yang tidak terdeteksi. Pasangan itu ditolak syarat 3, sehingga hasilnya `null`, bukan angka salah. Pada game4, `newest` ditolak syarat 3 pada dua pantulan yang lolos pada `score`, sedangkan `score` ditolak pada satu pantulan yang lolos pada `newest`.

## Pemilihan aturan urutan pukulan

Semua percobaan berikut memakai posisi TrackNet dan model yang sama.

**Percobaan yang tidak dipakai** (diuji offline pada split uji pada 7 Desember, sebelum game4 tersedia):

- **Mencari titik balik arah lintasan sebelum pukulan.** Hasilnya lebih buruk: pukulan tepat (±1 frame) turun dari 76/102 menjadi 64–73/102. Di gambar, arah bola tidak berbalik bersih karena perspektif dan bola tertutup pemain.
- **Menggabungkan pukulan yang berjarak ≤6–12 frame lalu mengambil yang paling awal.** Perbaikannya hanya 60→62 dari 75, sementara pukulan yang terlalu awal bertambah.

Karena memakai data uji, kedua hasil tersebut hanya dipakai sebagai alasan untuk tidak mengubah metode.

**Aturan yang dipakai: skor tertinggi.** Pemilihannya mengikuti tiga langkah.

1. **Simulasi pada game4, tanpa cek pemain (n=36 pasangan).** Dibanding aturan awal, selisih waktu terbang >25% turun dari 9 menjadi 6. Pada 9 pasangan yang pilihannya berubah, aturan baru lebih baik pada 8 dan lebih buruk pada 1 (uji tanda p=0,039). Varian "klaster 10 frame lalu skor" juga baik (7 lawan 0), tetapi memiliki satu parameter yang dipilih dari lima nilai. Karena itu aturan tanpa parameter yang dipilih.
2. **Kriteria ditetapkan sebelum evaluasi lengkap.** Aturan baru dipakai bila, pada evaluasi game4 dengan cek pemain, selisih >25% lebih sedikit dan cakupan tidak turun lebih dari 2 poin. Split uji hanya dilaporkan.
3. **Evaluasi lengkap.** Kriteria terpenuhi:

| Game4 (validation) | `score` | `newest` |
| --- | ---: | ---: |
| Cakupan terhadap ORACLE | 28/40 (70,0%) | 28/40 (70,0%) |
| Pukulan pipeline = pukulan label (±3 frame) | 89,3% | 71,4% |
| Selisih absolut, median | 5,3% | 6,7% |
| Selisih absolut, persentil 90 | 18,0% | 37,4% |
| Selisih ≤10% / >25% | 23 / 2 | 19 / 4 |
| Kecepatan pada pantulan palsu | 2 | 2 |

Simulasi split uji yang dijalankan sekali setelah aturan dikunci menunjukkan efek kecil: 4 pasangan lebih baik dan 2 lebih buruk (p=0,69). Hasil evaluasi lengkap split uji ada pada bagian Hasil.

**Percobaan yang tidak dipakai (9 Desember): coba kandidat berikutnya bila syarat 3 menolak.** Alasannya, pukulan dari pemain yang satu sisi dengan pantulan tidak mungkin menjadi penyebab pantulan itu. Kriteria ditetapkan sebelum evaluasi: dipakai bila pada game4 cakupan tidak turun, serta selisih >25% dan kecepatan pada pantulan palsu tidak bertambah. Kriteria tidak terpenuhi:

| Game4 (validation) | Dengan fallback | Tanpa fallback (dipakai) |
| --- | ---: | ---: |
| Cakupan terhadap ORACLE | 29/40 (72,5%) | 28/40 (70,0%) |
| Selisih >25% | 3 | 2 |
| Kecepatan pada pantulan palsu | 2 | 2 |

Satu-satunya pantulan game4 yang berubah (game4/Clip7, pantulan 440) mendapat 93,9 km/jam dari pukulan frame 406, sedangkan ORACLE 135,4 km/jam dari pukulan label 418 (−31%). Pukulan 418 tidak ada di antara kandidat pipeline. Pada split uji, yang hanya dilaporkan, fallback mengubah 3 pantulan. Dua menjadi benar (+9% dan −2%), sedangkan satu adalah pantulan palsu yang kini mendapat kecepatan. Akibatnya cakupan uji naik dari 68,3% menjadi 70,3%, selisih >25% tetap 5, dan kecepatan pada pantulan palsu naik dari 5 menjadi 6. Sekitar separuh pantulan yang terselamatkan mendapat angka salah, sehingga `null` dipertahankan.

## Verifikasi pada `AnalysisEngine` (13 Desember)

Setelah logika upload dipindah ke `AnalysisEngine` (PR #17), urutan skor dari PR #15 belum terbawa: engine masih mencoba pukulan dari yang paling baru. Urutan skor dipindahkan ke engine, lalu evaluasi split uji diulang dengan `--hit-order score`:

| Run | Model pantulan | Hasil |
| --- | --- | --- |
| Port engine | `2473fe0e…` (sama dengan pengukuran awal) | 130 baris per pantulan identik dengan run pada `main` |
| Model repo | `fad66041…` | `pairs.csv` identik byte per byte dengan run di atas |

Angka pada bagian Hasil berlaku untuk kode `development` dan model yang ada di repo.

## Titik awal kaki vs posisi bola

Pada ORACLE split uji, kecepatan dengan titik awal dari proyeksi posisi bola berbeda dengan median 22,2 km/jam dari versi kaki (persentil 90: 35,5; n=87). Pada game4 bedanya lebih besar (median 38,1 km/jam; n=32). Arahnya mengikuti geometri. Proyeksi bola di udara jatuh lebih jauh dari kamera daripada posisi sebenarnya, sehingga:

| Pemukul (split uji) | n | Bola > kaki | Bola < kaki | Median beda |
| --- | ---: | ---: | ---: | ---: |
| Sisi jauh | 55 | 42 | 13 | +21,1 km/jam |
| Sisi dekat | 32 | 0 | 32 | −16,2 km/jam |

Sisi ditentukan dari posisi bola label pada frame pukulan (y < 360 px = jauh).

## Kewajaran nilai

Tidak ada kecepatan terukur di dataset, sehingga nilai hanya dapat dibandingkan secara kasar dengan statistik publik:

- Rata-rata kecepatan forehand ATP sekitar 75 mph (≈121 km/jam), [ATP Tour](https://www.atptour.com/en/news/forehand). Nilai ini adalah kecepatan setelah lepas raket.
- Bola melambat sepanjang lintasan. Pada analisis servis Sampras, servis yang lepas raket sekitar 120 mph tinggal sekitar 87 mph sebelum memantul, [Tennisplayer.net](https://media.tennisplayer.net/members/mystheavyball/john_yandell/ball_speed_pro_tennis/ball_speed_pro_tennis_page1.html).

Median kecepatan ORACLE 117 km/jam pada split uji dan 134 km/jam pada game4 (campuran servis dan groundstroke) berada pada rentang yang masuk akal secara kasar. Nilai tertinggi 205–218 km/jam pada split uji berasal dari waktu terbang 8–10 frame (servis). Dengan resolusi 30 fps, selisih satu frame sudah mengubah hasil sekitar 10–12%, sehingga nilai tertinggi kemungkinan sedikit berlebih. Sebanyak 17 dari 101 pantulan ORACLE memiliki waktu terbang ≤12 frame.

## Keterbatasan

1. **Belum ada referensi kecepatan terukur.** Angka di atas adalah konsistensi terhadap ORACLE, bukan akurasi (D05).
2. **Resolusi waktu 1 frame.** Pada 30 fps, waktu terbang pendek seperti servis memiliki ketidakpastian ±10–12%. Video 60 fps mengurangi separuhnya.
3. **Jarak di bidang tanah.** Lintasan 3D bola sedikit lebih panjang, sehingga nilai cenderung sedikit lebih rendah dari rata-rata kecepatan 3D.
4. **Pemilihan pemukul.** Pemukul adalah orang terdekat ke bola. Pada ganda, pemain net yang dekat lintasan dapat terpilih.
5. **Data pemilihan aturan kecil.** Game4 hanya memberi 36–40 pasangan, dan posisi bolanya memakai backend `openvino_int8`, berbeda dari split uji.
6. **Status historis model pantulan.** Pada waktu evaluasi awal, default app masih model pretrained yang terpapar data uji. Default lokal kini menunjuk model train-only; detail pilihan dan artifact ada pada [laporan 05](05-model-analisis-bersama.md).
7. **Bobot model tidak masuk git.** `models/ctb_hit_split_train.cbm` harus disalin ke `models/` di server. Tanpa file itu, upload memakai metode lama dengan peringatan.
8. **Video kamera HP belum teruji.** [Laporan 03](03-uji-video-hp-test-up-01.md) menunjukkan lapangan belum terdeteksi pada video potret WhatsApp.

## Rekomendasi

1. Frontend memberi label "Kecepatan rata-rata (pukulan → pantulan)" dan menampilkan `null` sebagai "–", bukan 0.
2. Salin `models/ctb_hit_split_train.cbm` ke server dan cek `pipeline.speed_method` = `avg_hit_to_bounce` pada hasil pertama.
3. Untuk menaikkan cakupan, perbaiki deteksi pantulan dan pukulan, bukan aturan pasangan. Pantulan yang tidak terdeteksi adalah penyebab terbesar cakupan hilang (17 dari 32). Mencoba kandidat berikutnya saat syarat 3 menolak sudah diuji dan tidak dipakai.
4. Perbaiki deteksi pukulan yang terlambat (4 dari 5 selisih >25%) dan waktu sub-frame (perpotongan lintasan sebelum dan sesudah pantulan). Setel di game4, lalu ukur ulang di split uji.
5. Siapkan referensi terukur (D05), misalnya radar atau video 60 fps dengan jarak yang diketahui.
6. Sarankan perekaman 60 fps bila kecepatan servis penting.
7. Putuskan model pantulan default app: model dilatih ulang (threshold 0,35) atau tetap pretrained.

## Reproduksi

```
python -m unittest discover -s tests
python tools\train_bounce_catboost.py <Dataset> <game1> --event hit --tune-threshold
python tools\eval_tracknet.py <Dataset> --split validation --max-clips 0 --detectors tracknet --bounce catboost --tracker none --out eval_output\val
python tools\eval_speed.py <Dataset> --split validation --track-csv eval_output\val\frames_tracknet.csv --out eval_output\speed_val
python tools\eval_speed.py <Dataset> --split test --track-csv eval_output\frames_tracknet.csv --out eval_output\speed_test
```

Hasil ada di `eval_output/` (tidak masuk git).
