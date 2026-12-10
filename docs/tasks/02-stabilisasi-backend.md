# 02 — Stabilisasi backend

[Indeks tasks](README.md) · [Arsitektur](../docs/02-arsitektur-backend.md). Status: **belum selesai**. Semua butir terbuka berikut adalah pekerjaan implementasi, bukan hasil perubahan dokumentasi.

## B01 — Hapus angka kecepatan buatan

Prioritas: P1. Dependensi: keputusan representasi nilai tidak tersedia pada API.

Status: **sebagian**. Jalur upload (Prima Pratama, PR #2) tidak lagi memakai angka acak: `speed_kmh`, `max_speed_kmh`, dan `avg_speed_kmh` bernilai `null` bila tidak dapat dihitung, dan `total_shots` bernilai `null` karena deteksi pukulan belum ada. Batas yang tersisa: [pipeline.py](../app/vision/pipeline.py) jalur live masih memakai `np.random.uniform`; kecepatan di bawah `VIDEO_SPEED_MIN_KMH` (5 km/jam) pada upload juga menjadi `null`, sehingga kecepatan rendah yang valid belum dibedakan; uji skenario terkontrol belum ada.

- [ ] Hapus fallback `np.random.uniform` pada [video_service.py](../app/services/video_service.py) dan [pipeline.py](../app/vision/pipeline.py).
- [ ] Bedakan kecepatan rendah yang valid dari estimasi yang tidak dapat dihitung.
- [ ] Perbarui schema/ringkasan agar data tidak tersedia tidak menghasilkan statistik palsu.
- [ ] Uji input identik, data kurang, dan gerak lambat dengan ekspektasi yang diketahui.

Kriteria selesai: jalur produksi tidak menghasilkan pengukuran acak; keluaran deterministik pada skenario uji terkontrol dan status kegagalan eksplisit.

## B02 — Batasi prediksi ketika deteksi hilang

Prioritas: P1. Dependensi: tidak ada.

Status: **terbuka untuk live**. Evaluasi menemukan extrapolasi tanpa batas: pada game5/Clip15 posisi palsu berlanjut 39 frame sampai y = −59 px ([laporan 02](report/02-evaluasi-deteksi-bola-dan-pantulan.md)). Jalur upload sejak PR #5 tidak lagi memakai `BallTracker`; lintasan hanya berisi deteksi asli (`pipeline.gap_fill`), diuji oleh `test_trajectory_contains_only_real_detections` pada [test_video_upload.py](../tests/test_video_upload.py). Jalur live masih memakai `BallTracker`, sehingga butir di bawah belum dicentang.

- [ ] Simpan frame/timestamp deteksi nyata terakhir secara terpisah dari titik prediksi.
- [ ] Hentikan extrapolation setelah batas yang ditetapkan dan tandai sumber posisi.
- [ ] Uji dua deteksi diikuti kehilangan panjang, frame gap, dan deteksi kembali.

Kriteria selesai: [BallTracker](../app/vision/ball_tracker.py) tidak meneruskan prediksi tanpa batas dan tidak melaporkannya sebagai deteksi nyata.

## B03 — Validasi kalibrasi dan kualitas pemetaan

Prioritas: P1. Dependensi: konvensi empat sudut yang sudah ada di `CourtModel`. Perluasan mode diselaraskan dengan M03; penolakan geometri degenerat dapat dikerjakan sekarang.

Status: **sebagian (upload)**. Upload menolak `calibration_corners` yang bukan JSON empat titik dengan HTTP 400. Tanpa titik manual, upload mencoba deteksi court otomatis; bila gagal, `pipeline.calibration` bernilai `default_perspective`, `pipeline.court_reliable` bernilai `false`, dan koordinat lapangan, IN/OUT, serta kecepatan bernilai `null` (diuji oleh `test_guessed_calibration_leaves_court_fields_null`). Penolakan geometri degenerat dan jalur live belum dikerjakan.

- [ ] Tolak titik duplikat, kolinear, nilai nonfinite, serta homografi kosong/singular.
- [ ] Bedakan kalibrasi manual valid dari perspektif default yang hanya perkiraan.
- [ ] Berikan error/status yang konsisten pada upload, REST live, dan kontrol WebSocket.
- [ ] Uji empat titik identik, urutan salah, dan transformasi titik referensi yang diketahui.

Kriteria selesai: input gagal tidak mengembalikan `calibrated=true` dan tidak menghasilkan keputusan metrik seolah kalibrasi valid.

## B04 — Pisahkan state per sesi live

Prioritas: P1. Dependensi: identitas `session_id` yang sudah ada. Rancang pengikatan kalibrasi terlebih dahulu, kemudian gunakan kontrak tersebut pada I02.

Penanggung jawab: **Rizky Chandra**. Implementasi berlangsung pada branch turunan **`feat/live-session-state`** dari induk `feat/live-stream`. Status: **selesai pada level unit/API dengan sumber frame simulasi**. Implementasi dan delapan pengujian B04 ada pada `app/services/live_service.py`, `app/api/live.py`, dan `tests/test_live_sessions.py`. Target PR branch turunan adalah induk live, lalu induk menuju `development` setelah integrasi.

- [x] Buat pipeline/tracker/kalibrasi/counter/lintasan terpisah untuk setiap sesi.
- [x] Ikat perubahan kalibrasi REST dan WebSocket ke sesi yang dimaksud; REST menolak ID tidak aktif dengan 404.
- [x] Bersihkan state dan resource pada disconnect, idle timeout 60 detik, dan shutdown aplikasi.
- [x] Uji dua sesi sumber frame simulasi dengan lintasan/kalibrasi berbeda serta reconnect; kamera fisik dan resource model diuji pada integrasi I02/V02.

Kriteria selesai: perubahan satu sesi tidak mengubah telemetry atau kalibrasi sesi lain; state sesi baru bersih. Terpenuhi oleh delapan test khusus B04. Batas: setiap sesi menginisialisasi `VisionPipeline` sendiri sehingga memori dan throughput beberapa kamera perlu diukur pada V02/V03.

## B05 — Gunakan dasar waktu yang benar

Prioritas: P1. Dependensi: B02 dan kesepakatan field timestamp capture. Implementasikan kontrak backend pada task ini; I02 mengintegrasikan pengiriman timestamp dari client.

- [ ] Pisahkan timestamp capture/PTS dari waktu kedatangan dan waktu respons server.
- [ ] Hilangkan ketergantungan live pada asumsi tetap 30 FPS.
- [ ] Simpan timestamp kejadian kontak, bukan sekadar waktu frame yang mengonfirmasi kandidat.
- [ ] Uji 15/30/60 FPS, frame hilang, interval tidak seragam, dan timestamp tidak valid.

Kriteria selesai: gerak yang sama tidak menghasilkan kecepatan berbeda hanya karena frame dikirim lebih jarang; satuan dan basis waktu terdokumentasi.

## B06 — Validasi input dan penggunaan resource

Prioritas: P1. Dependensi: keputusan batas produk/akses pada V01. Implementasi riwayat I04 menggunakan kebijakan tersebut setelah validasi dasar tersedia.

Status: **sebagian**. Upload menolak JSON sudut yang salah (400) dan file di atas `MAX_UPLOAD_MB` (413, default 500 MB). Validasi konten/durasi media, frame WebSocket, CORS, dan uji video rusak belum dikerjakan.

- [ ] Validasi konten media, ukuran/durasi yang diterima, JSON sudut, dan frame WebSocket.
- [x] Validasi ID hasil sebelum menyusun path serta pertahankan path di direktori penyimpanan. Bukti: `_SAFE_ID` pada [analysis_service.py](../app/services/analysis_service.py) untuk baca dan simpan; `test_save_rejects_unsafe_video_id`.
- [ ] Tetapkan origin CORS dan akses endpoint sesuai deployment yang dipilih.
- [x] Pastikan capture/file handle dilepas saat berhasil maupun gagal; tetapkan cleanup input sementara. Lingkup: jalur upload. `VideoCapture` dilepas di `finally` pada `video_service.py` dan `court_detector.py` (PR #5); file upload dihapus setelah job selesai/gagal kecuali `KEEP_UPLOADS=true`. Bukti: `test_capture_released_when_detector_fails`.
- [ ] Uji video rusak, payload salah, permintaan berlebih sesuai batas yang disepakati, dan kegagalan decode.

Kriteria selesai: input ditolak dengan alasan terstruktur dan tidak meninggalkan resource/file sementara tanpa kebijakan.

## B07 — Pastikan penyimpanan hasil dapat dipercaya

Prioritas: P1. Dependensi: keputusan persistensi dasar pada V01. Perbaikan penulisan JSON dapat dilakukan sebelum perluasan riwayat I04.

Penanggung jawab: **Prima Pratama** untuk hasil upload. Status: **selesai untuk hasil upload** (PR #2 dan #5). Jalur live belum menyimpan hasil. Status job masih disimpan di memori proses dan hilang saat restart; hasil JSON yang sudah tersimpan tetap terbaca.

- [x] Propagasikan kegagalan simpan; jangan hanya mencetak error lalu mengklaim hasil tersimpan. Gagal simpan menjadi exception, job berstatus `failed`, dan hasil tidak masuk cache.
- [x] Gunakan penulisan yang tidak meninggalkan JSON setengah jadi. File sementara lalu `os.replace`.
- [x] Simpan nama asli input, hubungan ID upload/analisis, serta metadata model/kalibrasi. `job_id` = `video_id` = UUID file upload; `pipeline.original_filename`, `detector`, `tracknet_backend`, `bounce_method`, `calibration`, `court`, `created_at`.
- [x] Uji disk gagal ditulis, JSON rusak, dan pembacaan ulang setelah restart. Bukti: [test_video_upload.py](../tests/test_video_upload.py); restart disimulasikan dengan mengosongkan cache.

Kriteria selesai: status tersimpan sesuai kenyataan dan hasil dapat ditelusuri ke sumbernya.

## B08 — Satukan perilaku upload dan live

Prioritas: P1. Dependensi: B01–B05.

- [ ] Ekstrak kontrak inti pemrosesan frame/event yang dapat dipakai kedua jalur.
- [ ] Pertahankan perbedaan yang memang diperlukan untuk batch/stream tanpa menduplikasi rumus dan aturan kualitas.
- [ ] Bandingkan hasil sequence yang sama pada kedua adapter dengan timestamp yang setara.

Kriteria selesai: keputusan dan satuan konsisten; perbedaan yang tersisa dijelaskan dan diuji. Memindahkan kode saja tidak memenuhi task jika perilakunya masih berbeda tanpa alasan.
