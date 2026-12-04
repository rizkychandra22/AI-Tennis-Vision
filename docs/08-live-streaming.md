# Ketentuan umum live streaming

Pemilik jalur: **Rizky Chandra**. Dokumen ini menetapkan batas pekerjaan live sebelum fitur spesifik dikerjakan pada branch turunan. Status: **rancangan kerja**, bukan pernyataan bahwa tujuh fitur sudah berfungsi. Jalur video rekaman/upload dikerjakan Prima Pratama.

## Tujuan dan batas

Sistem menerima gambar permainan dari kamera saat sesi berlangsung, mengaitkan setiap frame dengan satu sesi, menjalankan analisis, lalu mengirim telemetry kepada client. Hasil harus dapat dibedakan antara terukur, perkiraan, dan tidak tersedia. Kalibrasi, lintasan, penghitung, dan kejadian satu sesi tidak boleh memengaruhi sesi lain.

Input minimum: identitas sesi, frame, ukuran frame, dan waktu pengambilan frame atau penanda bahwa waktu tersebut tidak tersedia. Kalibrasi memuat empat sudut lapangan dalam urutan dan satuan yang disepakati. Transport final, perangkat kamera, posisi kamera, resolusi/FPS, dan target latensi ditetapkan pada V01 sebelum penerimaan fitur. WebSocket JPEG yang ada sekarang dapat digunakan untuk percobaan awal; WebRTC saat ini baru menangani signaling.

Output yang diinginkan per frame atau event: identitas sesi, indeks frame, dasar waktu, status deteksi/tracking, posisi bola bila valid, lintasan terbatas, status kalibrasi, kandidat kontak, kecepatan beserta kualitasnya, dan keputusan IN/OUT hanya bila bukti kontak serta pemetaan lapangan mencukupi. Field dan bentuk respons final dibakukan bersama Prima agar video dan live memakai satuan serta arti yang sama. API saat ini masih perlu diubah untuk mencapai kontrak tersebut.

## Siklus sesi

1. Buka koneksi dan buat identitas sesi. Inisialisasi state temporal khusus sesi tersebut.
2. Terima frame dan waktu capture; validasi, urutkan, atau tolak frame yang tidak sesuai kebijakan antrean.
3. Kalibrasi kamera untuk sesi terkait; invalidasi atau minta ulang saat kamera bergeser.
4. Jalankan vision dan kirim telemetry/event yang merujuk ke sesi dan frame asal.
5. Saat disconnect, timeout, atau shutdown, hentikan pemrosesan serta lepaskan state dan resource. Reconnect harus mempunyai aturan jelas apakah membuat sesi baru atau melanjutkan sesi lama.

Rekaman sesi live ke file, riwayat hasil, autentikasi, dan penggunaan RTSP masih keputusan produk/integrasi; keberadaan mode live tidak otomatis menetapkan ketiganya.

## Urutan implementasi dan pengujian

| Tahap | Branch turunan yang disarankan | Bukti penerimaan |
| --- | --- | --- |
| Isolasi state dan kalibrasi | `feat/live-session-state` | Dua sesi berjalan tanpa pertukaran tracker, kalibrasi, trajectory, atau counter; reconnect bersih |
| Waktu dan kendali frame | `feat/live-frame-timing` | Timestamp capture, frame gap, urutan, dan frame terlambat diperlakukan konsisten |
| Kamera, transport, telemetry | `feat/live-camera-transport` | Sumber kamera nyata, status koneksi, reconnect, dan cleanup diuji pada perangkat target |
| Integrasi vision/model | `feat/live-model-integration` | Model terpilih bekerja pada frame live dengan versi dan preprocessing yang dicatat |
| Evaluasi end-to-end | `feat/live-validation` | Akurasi per fitur, latensi, frame drop, dan dua sesi diuji pada data/perangkat terpisah |

Nama branch pada tabel adalah usulan yang dibuat saat tiap tahap dimulai. Branch induk `feat/live-session-isolation` saat ini memuat ketentuan umum dan rencana integrasi saja. Setelah ketentuan disimpan pada induk, branch fitur spesifik dibuat **dari induk** dan PR-nya ditujukan kembali ke induk. Ketika seluruh pekerjaan live pada induk lolos pengujian, induk diajukan ke `development` untuk integrasi dengan jalur video Prima. Hindari membuat branch turunan dari perubahan induk yang belum tersimpan dalam commit.

Pengujian model dimulai pada **M01** dengan smoke test bobot, konfigurasi input/output, dan baseline pada split data yang sudah disiapkan. **M02–M06** menguji tiap kemampuan vision pada data terpisah dan mengintegrasikannya ke pipeline. Saat model masuk jalur live, **V02** menguji perilaku sesi, API, frame hilang, dan regresi; **V03** mengukur akurasi serta latensi pada rekaman kamera HP yang terpisah dari data pengembangan. Metrik/ambang penerimaan dan perangkat harus disepakati di **V01** sebelum klaim siap pakai. Laporan eksperimen menyimpan versi model, dataset/split, seed, perangkat, konfigurasi, metrik, dan contoh gagal.

Lihat [task model](../tasks/03-model-dan-pipeline.md), [task integrasi](../tasks/04-integrasi-aplikasi.md), dan [task validasi](../tasks/05-validasi-dan-rilis.md) untuk rincian serta status nyata.
