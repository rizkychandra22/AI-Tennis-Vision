# Progres dan daftar tugas

Diperbarui: **4 Desember 2026 — Asia/Jakarta**. [Dokumentasi backend](../docs/README.md).

Daftar ini merupakan catatan kerja, bukan persentase kesiapan produksi. `[x]` berarti item mempunyai bukti sesuai ruang lingkupnya; `[ ]` berarti belum selesai. Item bertanda **ditunda** tidak dimulai sampai instruksi pengguna berubah. Tidak ada pekerjaan aktif yang otomatis diluncurkan oleh file ini.

## Status per tahap

| Tahap | Status | Catatan |
| --- | --- | --- |
| Dokumentasi awal | Selesai sebagai snapshot kode dan inventaris | Perlu diperbarui saat implementasi berubah |
| [01 — Persiapan data](01-persiapan-data.md) | Persiapan teknis data lokal selesai; validasi lanjutan terbuka | Ekstraksi, decode, split/loader selesai; sinkronisasi/kontak, data HP, dan ketentuan upstream masih terbuka |
| [02 — Stabilisasi backend](02-stabilisasi-backend.md) | Belum selesai | Masalah review belum diperbaiki hanya karena sudah didokumentasikan |
| [03 — Model dan pipeline](03-model-dan-pipeline.md) | Belum selesai | Model tambahan belum terintegrasi atau dievaluasi pada proyek |
| [04 — Integrasi aplikasi](04-integrasi-aplikasi.md) | Belum selesai | UI masih prototipe, live belum terisolasi, WebRTC belum memproses track |
| [05 — Validasi dan rilis](05-validasi-dan-rilis.md) | Belum selesai | Belum ada hasil penerimaan end-to-end atau persetujuan rilis |

## Bukti yang sudah tersedia

- [x] DOC01 — Membuat dokumentasi ketentuan, arsitektur, stack, dataset, alur bisnis, API, dan panduan pengembangan. Bukti: [indeks docs](../docs/README.md).
- [x] DOC02 — Memetakan pekerjaan berikutnya ke checklist dengan prioritas dan kriteria selesai. Bukti: lima dokumen task pada tabel di atas.

Keberadaan modul API/vision dicatat sebagai baseline kode pada dokumen arsitektur; tidak dicentang sebagai tujuh fitur yang sudah memenuhi kebutuhan client. Bukti unduhan dan pemeriksaan data dicatat pada D01–D04 dan [hasil review data](../datasets/prepared/QUALITY_REVIEW.md).

## Prioritas yang diusulkan

### Fokus Rizky Chandra: live streaming

Jalur video rekaman/upload dikerjakan **Prima Pratama**. Jalur live saat permainan berlangsung dikerjakan **Rizky Chandra** dan menjadi fokus pendampingan asisten. Pembagian ini tidak menandai implementasi sebagai selesai.

1. B04/B05: pisahkan state per sesi dan gunakan dasar waktu capture yang jelas.
2. B01–B03 dan B08: pastikan hasil vision live valid serta koordinasikan perubahan modul bersama dengan jalur video.
3. I02 dan B06: sambungkan kamera, kalibrasi sesi, telemetry, antrean frame, reconnect, dan pelepasan resource.
4. I05: tetapkan transport berdasarkan perangkat; lengkapi ingest jika WebRTC atau RTSP dipilih.
5. D05 dan V01–V03: uji rekaman/sumber kamera yang mewakili penggunaan live, akurasi hasil, latensi, dan kestabilan sesi.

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
