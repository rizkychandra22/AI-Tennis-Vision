# Progres dan daftar tugas

Diperbarui: **7 Desember 2026 — Asia/Jakarta**. [Dokumentasi backend](../docs/README.md).

Daftar ini merupakan catatan kerja, bukan persentase kesiapan produksi. `[x]` berarti item mempunyai bukti sesuai ruang lingkupnya; `[ ]` berarti belum selesai. Item bertanda **ditunda** tidak dimulai sampai instruksi pengguna berubah. Tidak ada pekerjaan aktif yang otomatis diluncurkan oleh file ini.

## Status per tahap

| Tahap | Status | Catatan |
| --- | --- | --- |
| Dokumentasi awal | Selesai sebagai snapshot kode dan inventaris | Perlu diperbarui saat implementasi berubah |
| [01 — Persiapan data](01-persiapan-data.md) | Persiapan teknis data lokal selesai; validasi lanjutan terbuka | Ekstraksi, decode, split/loader selesai; sinkronisasi/kontak, data HP, dan ketentuan upstream masih terbuka |
| [02 — Stabilisasi backend](02-stabilisasi-backend.md) | Sedang dikerjakan | B04 sesi live selesai pada level unit/API; B07 selesai untuk hasil upload; B01, B03, B06 sebagian; B02, B05, B08 masih terbuka |
| [03 — Model dan pipeline](03-model-dan-pipeline.md) | Sebagian | TrackNet, CatBoost, dan court detector terhubung ke jalur upload dan diukur pada split uji TrackNet; angka bobot pretrained bocor karena ikut dilatih pada game uji; CatBoost yang dilatih ulang tanpa game uji mencapai F1 87,6% ([laporan 02](report/02-evaluasi-deteksi-bola-dan-pantulan.md)) |
| [04 — Integrasi aplikasi](04-integrasi-aplikasi.md) | Belum selesai | API job upload tersedia (I03 sebagian) dan frontend upload sedang dihubungkan; isolasi live sedang dikerjakan; WebRTC belum memproses track |
| [05 — Validasi dan rilis](05-validasi-dan-rilis.md) | Belum selesai | Belum ada hasil penerimaan end-to-end atau persetujuan rilis; uji video HP pertama gagal dan penyebabnya tercatat ([laporan 03](report/03-uji-video-hp-test-up-01.md)) |

## Bukti yang sudah tersedia

- [x] DOC01 — Membuat dokumentasi ketentuan, arsitektur, stack, dataset, alur bisnis, API, dan panduan pengembangan. Bukti: [indeks docs](../docs/README.md).
- [x] DOC02 — Memetakan pekerjaan berikutnya ke checklist dengan prioritas dan kriteria selesai. Bukti: lima dokumen task pada tabel di atas.

Keberadaan modul API/vision dicatat sebagai baseline kode pada dokumen arsitektur; tidak dicentang sebagai tujuh fitur yang sudah memenuhi kebutuhan client. Bukti unduhan dan pemeriksaan data dicatat pada D01–D04 dan [hasil review data](../datasets/prepared/QUALITY_REVIEW.md).

## Prioritas yang diusulkan

### Fokus Rizky Chandra: live streaming

Jalur video rekaman/upload dikerjakan **Prima Pratama**. Jalur live saat permainan berlangsung dikerjakan **Rizky Chandra** dan menjadi fokus pendampingan asisten. Pembagian ini tidak menandai implementasi sebagai selesai.

| Urutan | Pekerjaan | Hasil yang harus dibuktikan |
| --- | --- | --- |
| 1 | **B04 — isolasi sesi live** | Selesai unit/API dengan frame simulasi; kamera fisik dan beban pipeline diteruskan ke I02/V02 |
| 2 | B02, B03, B01 — kebenaran hasil dasar | Prediksi berhenti ketika deteksi lama hilang, kalibrasi invalid ditolak, dan kecepatan tanpa bukti tidak diisi angka acak |
| 3 | B05 — kontrak waktu | Timestamp capture dan waktu server dibedakan; frame gap/interval tidak seragam ditangani; selaraskan schema dengan Prima |
| 4 | I02 dan B06 — kamera sampai telemetry | Kamera mengirim frame/timestamp ke sesi yang benar, hasil tampil live, antrean dibatasi, reconnect dan cleanup diuji |
| 5 | B08 dan integrasi dengan I03 | Kontrak vision video/live konsisten dan pemrosesan video milik Prima tidak menghambat live |
| 6 | M01–M06, D05, V01–V03 sesuai dependensi | Evaluasi baseline/model pada sumber kamera yang relevan, uji akurasi, latensi, frame drop, dan kestabilan sesi |

Branch induk **`feat/live-stream`** memuat [ketentuan umum live](../docs/08-live-streaming.md). B04 selesai pada level unit/API di branch turunan `feat/live-session-state`; delapan test khusus B04 lulus. Validasi kamera fisik/resource model dilakukan pada I02/V02. Setiap branch turunan diajukan ke induk; induk diajukan ke `development` setelah integrasi live diuji. Panduan: [alur branch tim](../docs/07-panduan-pengembangan.md#alur-branch-tim).

Pengujian model: **M01** untuk smoke test dan baseline bobot, **M02–M06** untuk pengujian tiap fitur vision, **V02** untuk regresi/integrasi live, dan **V03** untuk akurasi serta latensi sistem pada data kamera HP yang terpisah. Kriteria dan perangkat ditetapkan lebih awal pada **V01**; hasil eksperimen dicatat sebelum model dipakai sebagai klaim fitur.

WebSocket JPEG yang sudah ada dapat dipakai sebagai baseline awal I02. Keputusan transport final I05 mengikuti perangkat dan kebutuhan latensi pada V01; WebRTC/RTSP hanya diimplementasikan jika dipilih. Penetapan skenario V01 dapat berjalan sejak awal agar pengujian tidak menunggu akhir proyek.

I01 dan implementasi pemrosesan video I03 menjadi tanggung jawab Prima Pratama. Pengujian bahwa upload tidak menghambat live serta kontrak modul vision/hasil merupakan pekerjaan integrasi bersama Prima Pratama dan Rizky Chandra. Penyimpanan rekaman sesi live masih perlu ditentukan cakupannya.

### Prioritas keseluruhan proyek

1. **P1:** B01–B05: kebenaran angka, tracking, kalibrasi, isolasi sesi, dan waktu.
2. **P1:** B06–B08 dan I03: input/resource, penyimpanan, penyatuan pipeline, dan pemrosesan video tanpa memblokir live.
3. **P1:** D04–D06 dan M01–M06: kesiapan data, baseline model, serta evaluasi tujuh fitur.
4. **P1/P2:** I01–I05 dan V01–V04: alur pengguna nyata, kontrak, evaluasi, dan kesiapan rilis.

Beberapa pekerjaan dapat dilakukan tanpa menunggu semua model selesai, misalnya menyepakati metrik V01 atau menguji integritas input B06. Dependensi pada setiap task menjelaskan bagian yang memang harus tersedia lebih dahulu.

## Cara memperbarui task

Tiap task mempunyai ID tetap, prioritas, status, dependensi, checklist, dan kriteria selesai. Saat selesai, centang butir yang benar-benar sudah terpenuhi serta tambahkan bukti berupa path laporan, hasil test, atau commit. Jika pekerjaan baru sebagian selesai, biarkan statusnya **sebagian**; jangan mencentang kriteria penerimaan yang belum diuji.

Jika sebuah keputusan belum dibuat, catat pada task terkait beserta dampaknya. Jangan mengganti nilai yang belum diketahui dengan angka target buatan. Pemilihan worker, database, model final, dan target akurasi masih terbuka.

## Pekerjaan yang sengaja ditunda

Roboflow, OpenSportsLab, dan InOrOut belum diunduh. Arahan pengguna terakhir adalah mengerjakan data yang tersedia karena akses akun belum siap. Persiapan dilanjutkan untuk TrackNet, Court Keypoints, dan Mendeley. Task D07 menyimpan langkah unduhan yang dapat dilanjutkan ketika pengguna mengaktifkannya kembali.

## Laporan analisis

- [Analisis hasil upload `test-up-01.mp4`](report/01-analisis-hasil-upload.md) — temuan kalibrasi, IN/OUT, pantulan dan timestamp, speed, keterlacakan JSON, serta latensi pemrosesan.
- [Evaluasi deteksi bola dan pantulan pada split uji TrackNet](report/02-evaluasi-deteksi-bola-dan-pantulan.md) — TrackNet vs detector repo, CatBoost vs heuristik y, extrapolasi `BallTracker`, kebocoran data bobot pretrained, CatBoost yang dilatih ulang pada split train, dan biaya inferensi.
- [Uji video kamera HP `test-up-01`](report/03-uji-video-hp-test-up-01.md) — kalibrasi otomatis gagal, deteksi bola parsial, deteksi palsu pada benda diam, pengaruh format potret dan kompresi, mode tunggal/ganda, serta rekomendasi perekaman.
- [Evaluasi kecepatan pukulan ke pantulan](report/04-evaluasi-kecepatan-pukulan-ke-pantulan.md) — definisi kecepatan rata-rata, deteksi pukulan CatBoost, cakupan dan selisih terhadap ORACLE pada split uji, titik awal kaki vs bola, serta keterbatasan resolusi 30 fps.
- [Model analisis bersama: bounce, speed, dan IN/OUT](report/05-model-analisis-bersama.md) — penyatuan `AnalysisEngine`, pelatihan CatBoost split train-only, dan pemeriksaan `test-up-01.mp4`.
- [Review progres backend & audit hasil upload `test-up-01.mp4`](report/06-review-progres-dan-uji-test.md) — status test suite (`47/48`), rincian temuan run terbaru `eceaf779`, dan checklist perbaikan prioritas (BE-01 s.d. BE-06).
