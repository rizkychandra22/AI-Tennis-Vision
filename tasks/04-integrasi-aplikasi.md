# 04 — Integrasi backend dan alur pengguna

[Indeks tasks](README.md) · [Alur bisnis](../docs/05-alur-bisnis.md) · [API aktif](../docs/06-kontrak-api.md). Status: **belum selesai**.

Pembagian tim per 4 Desember 2026: **Rizky Chandra** mengerjakan **live streaming permainan**; **Prima Pratama** mengerjakan **video rekaman/upload**. Model, modul vision, dan kontrak hasil menjadi titik integrasi bersama.

## I01 — Upload hingga hasil nyata

Penanggung jawab jalur: **Prima Pratama (video)**.

Prioritas: P1. Dependensi: B01, B03, B06, B07; kontrak pemrosesan I03.

Status: **backend siap, frontend sedang dihubungkan**. Endpoint job, status/progres, hasil, dan daftar hasil tersedia ([video-api.md](../docs/video-api.md)). Uji frontend pertama tercatat pada [laporan 01](report/01-analisis-hasil-upload.md). Butir frontend di bawah dicentang setelah perubahan repository frontend diuji.

- [ ] Hubungkan tombol Proses frontend ke API dan kirim file/kalibrasi yang benar.
- [ ] Tampilkan status pemrosesan, error input/server, serta hasil berdasarkan respons nyata.
- [ ] Pisahkan data demonstrasi dari hasil pengguna.
- [ ] Tampilkan lintasan, kontak, kecepatan, dan IN/OUT sesuai kualitas yang disediakan API.
- [ ] Uji perjalanan pengguna dari memilih file sampai membaca hasil dan membuka kembali hasilnya.

Kriteria selesai: alur tidak berhenti pada alert; ID dan metrik tampilan berasal dari analisis yang sama. Jika API memakai status job baru, client tidak menganggap penerimaan job sebagai hasil selesai.

## I02 — Kamera live dan protokol per sesi

Penanggung jawab jalur: **Rizky Chandra (live streaming)**.

Prioritas: P1. Dependensi: B04, B05, B06, B08.

- [ ] Hubungkan sumber frame kamera dengan transport yang dipilih dan definisikan timestamp capture.
- [ ] Kaitkan frame, kalibrasi, error, dan telemetry dengan identitas sesi.
- [ ] Tentukan kebijakan frame terlambat/antrean, reconnect, dan penghentian.
- [ ] Uji dua sumber bersamaan, jaringan terputus, serta kalibrasi satu sesi tanpa memengaruhi sesi lain.

Kriteria selesai: telemetry dan lifecycle bisa diikuti per sesi, latensi diukur, dan frontend menunjukkan keadaan koneksi sebenarnya.

## I03 — Pekerjaan video tanpa memblokir server

Penanggung jawab jalur: **Prima Pratama (video)**; pengujian dampak terhadap live dilakukan bersama Rizky Chandra.

Prioritas: P1. Dependensi: keputusan eksekusi worker dan kontrak API; B07 untuk persistensi.

Status: **sebagian**. Job berjalan di `ThreadPoolExecutor` dalam proses server (`VIDEO_JOB_WORKERS`, default 1), dan satu video diproses dalam satu waktu. Gagal proses menjadi status `failed` dengan pesan error. Status job hilang saat server restart; hasil yang sudah tersimpan tetap terbaca.

- [x] Pindahkan pemrosesan video berat keluar dari event loop request/live. Bukti: [job_service.py](../app/services/job_service.py); `POST /analyze` memakai handler sinkron yang dijalankan di threadpool.
- [x] Tentukan apakah target memakai job asynchronous, status, progres, retry, dan pembatalan; dokumentasikan kontraknya. Dipakai: job async, status, progres, ETA. Retry dan pembatalan belum disediakan. Kontrak: [video-api.md](../docs/video-api.md).
- [ ] Pilih teknologi worker/antrean sesuai kebutuhan deployment, tanpa mengasumsikan komponen tersebut sudah ada.
- [ ] Uji upload panjang bersama sesi live dan request health/hasil.
- [ ] Tetapkan perilaku saat worker gagal atau proses server restart.

Kriteria selesai: request lain tidak tertahan oleh satu analisis video, dan client dapat mengetahui status/kegagalannya secara konsisten. Thread/worker saja tidak cukup jika state/persistensi masih tidak sesuai kontrak.

## I04 — Riwayat, identitas sumber, dan akses hasil

Penanggung jawab: **Prima Pratama dan Rizky Chandra**, mengikuti jenis sumber hasil. Kebutuhan riwayat/rekaman live belum ditetapkan.

Prioritas: P1/P2 sesuai keputusan produk. Dependensi: B06, B07, I01.

- [ ] Putuskan kebutuhan daftar riwayat, pagination, retensi/penghapusan, dan akses antar pengguna.
- [x] Simpan hubungan input, hasil, versi model, dan kalibrasi agar riwayat dapat ditelusuri. Lingkup: hasil upload; lihat B07.
- [ ] Buat API daftar/detail sesuai keputusan dan hubungkan halaman History yang masih memakai mock. API `GET /results` dan `GET /result/{video_id}` tersedia; History belum terhubung.
- [ ] Putuskan apakah pemutaran video asli/overlay termasuk lingkup; jangan menampilkan tombol seolah artefaknya sudah ada.
- [x] Uji pembacaan hasil setelah restart serta kegagalan penyimpanan. Lingkup: hasil upload; bukti [test_video_upload.py](../tests/test_video_upload.py).

Kriteria selesai: riwayat berasal dari penyimpanan nyata, akses sesuai kebutuhan yang disepakati, dan metadata input tidak tertukar dengan UUID internal.

## I05 — WebRTC dan RTSP

Penanggung jawab jalur: **Rizky Chandra (live streaming)**. Pemilihan transport masih terbuka.

Prioritas: P2. Status: **rencana, cakupan transport perlu dipastikan**. Dependensi: I02 dan keputusan mode live.

- [ ] Putuskan transport yang masuk milestone berikutnya berdasarkan perangkat dan kebutuhan client.
- [ ] Jika WebRTC dipilih, konsumsi track video, teruskan frame/timestamp ke pipeline, dan kirim telemetry.
- [ ] Jika RTSP dipilih, implementasikan ingest, validasi sumber, reconnect, serta penutupan capture.
- [ ] Uji negosiasi gagal, transport putus, dan pelepasan resource saat shutdown.

Kriteria selesai: transport yang dipilih menghasilkan frame dan analisis nyata. Keberhasilan SDP answer atau adanya kolom URL RTSP pada UI bukan bukti integrasi selesai.
