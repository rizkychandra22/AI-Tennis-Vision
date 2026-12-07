# Ketentuan proyek

Tanggal acuan: **3 Desember 2026**. [Indeks dokumentasi](README.md).

## Kebutuhan yang disampaikan client

| ID | Fitur | Keluaran yang diperlukan | Kondisi sekarang |
| --- | --- | --- | --- |
| F01 | Ball Detection | Keberadaan dan posisi bola per frame | YOLO umum dan fallback warna tersedia; akurasi belum tervalidasi |
| F02 | Ball Tracking | Pergerakan serta lintasan antarframe | Riwayat dan extrapolation tersedia; batas kehilangan deteksi masih bermasalah |
| F03 | Ball Landing Detection | Waktu dan posisi kontak bola dengan lapangan | Kandidat bounce dari perubahan koordinat vertikal; belum menjadi deteksi kontak tervalidasi |
| F04 | Speed Estimation | Estimasi kecepatan dalam km/jam | Upload: kecepatan rata-rata pukulan ke pantulan, belum dibandingkan dengan referensi terukur ([laporan 04](../tasks/report/04-evaluasi-kecepatan-pukulan-ke-pantulan.md)); live masih fallback acak |
| F05 | Court Detection | Garis/area atau keypoint lapangan | Belum ada detektor lapangan otomatis di runtime |
| F06 | Court Calibration | Transformasi koordinat kamera ke lapangan | Homografi empat titik tersedia; validasi geometri belum memadai |
| F07 | IN/OUT Classification | Keputusan berdasarkan titik kontak dan batas area bermain | Logika geometri tersedia; bergantung pada kualitas kontak dan kalibrasi |

Keberadaan tujuh fitur dalam daftar kebutuhan tidak berarti ketujuhnya sudah selesai. Checklist implementasi ada di [tasks](../tasks/README.md).

## Lingkup aplikasi

Prototipe memuat rencana input video rekaman dan kamera live. Backend sudah mempunyai endpoint upload dan WebSocket JPEG. WebRTC baru mempunyai signaling, sedangkan input RTSP belum mempunyai jalur ingest. Detail prioritas mode live, jenis kamera, dan deployment masih perlu diputuskan; jangan menjadikannya dukungan yang sudah tersedia.

Keluaran utama yang dituju adalah hasil analisis dengan identitas sumber, lintasan, kejadian kontak, estimasi kecepatan, keputusan IN/OUT, dan ringkasan. Video beranotasi, pemutaran ulang hasil, daftar riwayat, autentikasi, serta pemisahan hasil antar pengguna belum diimplementasikan sebagai satu alur aplikasi lengkap.

## Ketentuan teknis yang diusulkan

Ketentuan berikut menjadi acuan implementasi dan pengujian, bukan klaim bahwa kode sudah memenuhinya atau SLA yang telah disetujui client.

1. Nilai hasil harus berasal dari pengukuran/estimasi yang dapat ditelusuri. Angka acak tidak boleh menggantikan pengukuran gagal pada jalur hasil nyata.
2. Bedakan deteksi nyata, posisi hasil prediksi, data tidak tersedia, dan hasil yang kualitasnya tidak cukup. Schema saat ini belum menyediakan seluruh status tersebut.
3. Klaim IN/OUT memerlukan kalibrasi dan titik kontak yang valid. Perspektif perkiraan dari ukuran frame harus ditandai sebagai perkiraan, bukan kalibrasi kamera yang terverifikasi.
4. Simpan satuan dan dasar waktu secara eksplisit. Timestamp frame sumber, waktu kedatangan jaringan, dan waktu server memiliki arti berbeda.
5. Pisahkan state tracker, kalibrasi, bounce, dan penghitung per video/sesi. Sesi baru tidak boleh mewarisi state kamera lain.
6. Tandai `/sample` dan data UI contoh sebagai data demonstrasi. Data contoh tidak boleh menjadi bukti hasil eksperimen.
7. Jika ketidakpastian terlalu besar, target perilakunya adalah hasil tidak tersedia/tidak dapat diputuskan dengan alasan yang jelas. Status ini masih perlu dirancang pada API.
8. Simpan sumber dataset, versi, checksum, konvensi anotasi, dan pemisahan train/validation/test agar eksperimen bisa diulang.

## Batas dan keputusan yang belum ditetapkan

| Keputusan | Mengapa perlu diputuskan | Task |
| --- | --- | --- |
| Kecepatan yang dilaporkan: proyeksi bidang atau estimasi kecepatan ruang | Homografi bidang lapangan tidak otomatis merekonstruksi gerak bola di udara. Upload sudah memakai kecepatan rata-rata bidang dari kaki pemukul ke pantulan; live belum | M04 |
| Nomor pertandingan tunggal/ganda dan penilaian servis/rally | Area IN berbeda; upload menerima `game_mode` singles/doubles, live belum, servis/rally belum dibedakan | M05 |
| Toleransi garis, posisi kontak, dan ketidakpastian | Radius bola di kode belum merupakan model jejak kontak yang tervalidasi | M05, V01 |
| Kamera, resolusi, FPS, CPU/GPU, dan target latensi | Menentukan batas operasional serta cara evaluasi | V01 |
| Batas upload, retensi video, akses hasil, dan kebutuhan pengguna | Belum ada kebijakan yang lengkap pada runtime | B06, I04 |
| Ambang akurasi yang diterima client | Belum ada angka target yang disepakati | V01 |

Tidak ada target akurasi, klaim presisi sentimeter, atau SLA real-time yang dinyatakan tercapai dalam dokumentasi ini.

## Ketentuan pengerjaan dan penyelesaian

- Gunakan data yang sudah tersedia untuk audit/eksperimen yang relevan. **Roboflow, OpenSportsLab, dan InOrOut tetap ditunda** sampai ada instruksi lanjutan.
- Perubahan model/konvensi koordinat harus menyertakan dampaknya pada schema, preprocessing, dan hasil evaluasi.
- Jangan commit `.env`, token, dataset mentah, arsip besar, atau bobot model. Simpan kode, metadata sumber, dan laporan yang layak masuk Git sesuai [gitignore](../.gitignore).
- Sebuah fitur dinyatakan selesai setelah implementasi terhubung, kasus gagal ditangani, evaluasi yang relevan dicatat, dan checklist penerimaannya terpenuhi. Lolos build atau tersedianya file model saja belum cukup.
- Threshold dan keputusan produk yang belum disepakati dicatat sebagai keputusan terbuka, bukan diisi dengan asumsi seolah-olah berasal dari client.
