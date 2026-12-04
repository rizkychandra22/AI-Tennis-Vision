# 02 — Stabilisasi backend

[Indeks tasks](README.md) · [Arsitektur](../docs/02-arsitektur-backend.md). Status: **belum selesai**. Semua butir terbuka berikut adalah pekerjaan implementasi, bukan hasil perubahan dokumentasi.

## B01 — Hapus angka kecepatan buatan

Prioritas: P1. Dependensi: keputusan representasi nilai tidak tersedia pada API.

- [ ] Hapus fallback `np.random.uniform` pada [video_service.py](../app/services/video_service.py) dan [pipeline.py](../app/vision/pipeline.py).
- [ ] Bedakan kecepatan rendah yang valid dari estimasi yang tidak dapat dihitung.
- [ ] Perbarui schema/ringkasan agar data tidak tersedia tidak menghasilkan statistik palsu.
- [ ] Uji input identik, data kurang, dan gerak lambat dengan ekspektasi yang diketahui.

Kriteria selesai: jalur produksi tidak menghasilkan pengukuran acak; keluaran deterministik pada skenario uji terkontrol dan status kegagalan eksplisit.

## B02 — Batasi prediksi ketika deteksi hilang

Prioritas: P1. Dependensi: tidak ada.

- [ ] Simpan frame/timestamp deteksi nyata terakhir secara terpisah dari titik prediksi.
- [ ] Hentikan extrapolation setelah batas yang ditetapkan dan tandai sumber posisi.
- [ ] Uji dua deteksi diikuti kehilangan panjang, frame gap, dan deteksi kembali.

Kriteria selesai: [BallTracker](../app/vision/ball_tracker.py) tidak meneruskan prediksi tanpa batas dan tidak melaporkannya sebagai deteksi nyata.

## B03 — Validasi kalibrasi dan kualitas pemetaan

Prioritas: P1. Dependensi: konvensi empat sudut yang sudah ada di `CourtModel`. Perluasan mode diselaraskan dengan M03; penolakan geometri degenerat dapat dikerjakan sekarang.

- [ ] Tolak titik duplikat, kolinear, nilai nonfinite, serta homografi kosong/singular.
- [ ] Bedakan kalibrasi manual valid dari perspektif default yang hanya perkiraan.
- [ ] Berikan error/status yang konsisten pada upload, REST live, dan kontrol WebSocket.
- [ ] Uji empat titik identik, urutan salah, dan transformasi titik referensi yang diketahui.

Kriteria selesai: input gagal tidak mengembalikan `calibrated=true` dan tidak menghasilkan keputusan metrik seolah kalibrasi valid.

## B04 — Pisahkan state per sesi live

Prioritas: P1. Dependensi: identitas `session_id` yang sudah ada. Rancang pengikatan kalibrasi terlebih dahulu, kemudian gunakan kontrak tersebut pada I02.

Penanggung jawab: **Rizky Chandra**. Tahap implementasi pertama jalur live akan dikerjakan pada branch turunan **`feat/live-session-state`** dari induk `feat/live-session-isolation`. Status: baru ketentuan umum pada induk; implementasi belum dimulai. Target PR branch turunan adalah induk live, lalu induk menuju `development` setelah pengujian.

- [ ] Buat pipeline/tracker/kalibrasi/counter terpisah untuk setiap sumber.
- [ ] Ikat perubahan kalibrasi ke sesi yang dimaksud.
- [ ] Bersihkan state dan resource pada disconnect, timeout, dan penutupan aplikasi.
- [ ] Uji dua kamera dengan lintasan/kalibrasi berbeda serta reconnect.

Kriteria selesai: perubahan satu sesi tidak mengubah telemetry atau kalibrasi sesi lain; state sesi baru bersih.

## B05 — Gunakan dasar waktu yang benar

Prioritas: P1. Dependensi: B02 dan kesepakatan field timestamp capture. Implementasikan kontrak backend pada task ini; I02 mengintegrasikan pengiriman timestamp dari client.

- [ ] Pisahkan timestamp capture/PTS dari waktu kedatangan dan waktu respons server.
- [ ] Hilangkan ketergantungan live pada asumsi tetap 30 FPS.
- [ ] Simpan timestamp kejadian kontak, bukan sekadar waktu frame yang mengonfirmasi kandidat.
- [ ] Uji 15/30/60 FPS, frame hilang, interval tidak seragam, dan timestamp tidak valid.

Kriteria selesai: gerak yang sama tidak menghasilkan kecepatan berbeda hanya karena frame dikirim lebih jarang; satuan dan basis waktu terdokumentasi.

## B06 — Validasi input dan penggunaan resource

Prioritas: P1. Dependensi: keputusan batas produk/akses pada V01. Implementasi riwayat I04 menggunakan kebijakan tersebut setelah validasi dasar tersedia.

- [ ] Validasi konten media, ukuran/durasi yang diterima, JSON sudut, dan frame WebSocket.
- [ ] Validasi ID hasil sebelum menyusun path serta pertahankan path di direktori penyimpanan.
- [ ] Tetapkan origin CORS dan akses endpoint sesuai deployment yang dipilih.
- [ ] Pastikan capture/file handle dilepas saat berhasil maupun gagal; tetapkan cleanup input sementara.
- [ ] Uji video rusak, payload salah, permintaan berlebih sesuai batas yang disepakati, dan kegagalan decode.

Kriteria selesai: input ditolak dengan alasan terstruktur dan tidak meninggalkan resource/file sementara tanpa kebijakan.

## B07 — Pastikan penyimpanan hasil dapat dipercaya

Prioritas: P1. Dependensi: keputusan persistensi dasar pada V01. Perbaikan penulisan JSON dapat dilakukan sebelum perluasan riwayat I04.

- [ ] Propagasikan kegagalan simpan; jangan hanya mencetak error lalu mengklaim hasil tersimpan.
- [ ] Gunakan penulisan yang tidak meninggalkan JSON setengah jadi.
- [ ] Simpan nama asli input, hubungan ID upload/analisis, serta metadata model/kalibrasi.
- [ ] Uji disk gagal ditulis, JSON rusak, dan pembacaan ulang setelah restart.

Kriteria selesai: status tersimpan sesuai kenyataan dan hasil dapat ditelusuri ke sumbernya.

## B08 — Satukan perilaku upload dan live

Prioritas: P1. Dependensi: B01–B05.

- [ ] Ekstrak kontrak inti pemrosesan frame/event yang dapat dipakai kedua jalur.
- [ ] Pertahankan perbedaan yang memang diperlukan untuk batch/stream tanpa menduplikasi rumus dan aturan kualitas.
- [ ] Bandingkan hasil sequence yang sama pada kedua adapter dengan timestamp yang setara.

Kriteria selesai: keputusan dan satuan konsisten; perbedaan yang tersisa dijelaskan dan diuji. Memindahkan kode saja tidak memenuhi task jika perilakunya masih berbeda tanpa alasan.
