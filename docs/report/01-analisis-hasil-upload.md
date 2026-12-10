# Laporan Analisis Hasil Upload `test-up-01.mp4`

Tanggal: **6 Desember 2026**  
Ruang lingkup: **analisis hasil saja; tidak ada perubahan kode**  
Record hasil: [`ac000db9-8b36-4502-af79-7fbfceb016d6.json`](../../data/results/ac000db9-8b36-4502-af79-7fbfceb016d6.json)

## Ringkasan

Pipeline berhasil memproses video dan menghasilkan lintasan serta satu kandidat pantulan. Namun, hasil koordinat lapangan, keputusan IN/OUT, dan kecepatan belum dapat dipakai sebagai hasil yang tepercaya karena kalibrasi lapangan otomatis gagal dan pipeline memakai perspektif tebakan. Pemrosesan juga sangat lambat dibanding durasi klip.

Pengamatan pengguna menyatakan jumlah satu pantulan tampak benar. Timestamp pantulan tetap perlu dicocokkan kembali dengan frame video untuk menentukan waktunya dengan lebih tepat.

## Data yang tercatat

| Item | Hasil |
| --- | --- |
| Nama video sumber | `test-up-01.mp4` |
| ID hasil | `ac000db9-8b36-4502-af79-7fbfceb016d6` |
| Durasi / frame rate sumber | 2,07 detik / 29,52 FPS |
| Jumlah frame diproses | 61 |
| Frame dengan deteksi bola | 58 dari 61 |
| Detector / perangkat | TrackNet / Torch pada CPU |
| Metode deteksi pantulan | CatBoost |
| Pantulan kandidat | 1, frame 47, timestamp 1,592 detik |
| Hasil klasifikasi kandidat | OUT |
| Kecepatan kandidat | 6,1 km/jam |
| Waktu pemrosesan | 197,3 detik, sekitar 0,31 frame/detik |

## Temuan

### Kalibrasi, koordinat, dan IN/OUT

Jalur upload mencoba kalibrasi lapangan otomatis. Model `models/court_model.pt` tidak ditemukan, sehingga sistem memakai `default_perspective`. Mode upload tidak seharusnya bergantung pada titik kalibrasi yang ditetapkan untuk sesi live; ia perlu kalibrasi otomatis yang valid atau mekanisme kalibrasi upload tersendiri. Perspektif tebakan bukan pengganti kalibrasi.

Record mencatat koordinat lapangan `(-66.54, -9.86)` dan jarak ke garis `5492.1 cm`, sekaligus memberi peringatan bahwa koordinat dan IN/OUT belum dapat dipercaya. Karena itu, label OUT saat ini tidak boleh dianggap keputusan final. Jika kalibrasi tidak valid, status IN/OUT dan koordinat lapangan semestinya diperlakukan sebagai tidak diketahui, bukan angka/label pasti.

### Pantulan dan timestamp

Model menemukan satu kandidat pantulan pada frame 47 dan menghitung timestamp dari indeks frame dibagi FPS, menghasilkan 1,592 detik. Jumlah satu pantulan sesuai pengamatan awal pengguna, tetapi belum divalidasi frame demi frame pada laporan ini karena video sumber tidak tersedia di workspace saat peninjauan.

Pada 29,52 FPS, satu interval frame sekitar 0,034 detik. Timestamp dengan tiga angka desimal tidak berarti ketelitian temporal satu milidetik. Timestamp kandidat harus dicocokkan dengan frame kontak yang terlihat; bila diperlukan, hasil sebaiknya menyertakan indeks frame dan rentang ketidakpastian setidaknya berdasarkan resolusi frame sumber.

### Kecepatan

Nilai 6,1 km/jam berasal dari metode `instant_pre_bounce` yang pipeline tandai sementara. Metode ini memproyeksikan posisi bola sebelum pantulan ke koordinat lapangan; dengan kalibrasi yang gagal, estimasi kecepatan tersebut tidak dapat dipercaya. Nilai kecepatan perlu dinyatakan tidak tersedia sampai kalibrasi dan metode estimasinya tervalidasi.

### Deteksi bola dan keterkaitan JSON dengan video

Pipeline melaporkan bola pada 58 dari 61 frame. Hitungan ini belum membuktikan bahwa semua posisi tersebut benar. `trajectory_sample` memberi titik lintasan, indeks frame, timestamp, confidence, serta koordinat, tetapi perlu dicocokkan dengan video atau visualisasi lintasan pada frame sumber untuk menilai false positive dan ketepatan posisi.

File MP4 tidak ditemukan di workspace saat laporan dibuat; yang tersedia adalah record JSON. Karena itu, validasi visual timestamp dan posisi bola belum dilakukan di sini. Agar hasil dapat diaudit, hasil JSON dan tampilan frontend perlu mempertahankan tautan yang jelas ke nama/ID klip serta waktu dan frame sumber yang sama.

### Waktu pemrosesan

Klip berdurasi 2,07 detik memerlukan 197,3 detik untuk diproses. `29,52 FPS` adalah frame rate sumber video, sedangkan throughput pemrosesan yang tercatat hanya sekitar `0,31 frame/detik`. Keduanya harus dibedakan di ringkasan hasil agar pengguna tidak mengira throughput sebagai performa analisis.

Record menunjukkan TrackNet memakai Torch pada CPU. Penyebab dominan latensi belum diukur per tahap. Sebelum memilih optimasi atau mengganti backend, ukur waktu inisialisasi model, deteksi bola, deteksi/kalibrasi lapangan, deteksi pantulan, dan serialisasi secara terpisah; lalu benchmark backend yang tersedia sambil membandingkan hasil deteksinya.

## Tindak lanjut yang disarankan

Prioritas analisis dan validasi berikutnya:

1. Sediakan video sumber yang sama dan cocokkan frame 47 serta titik sekitar kontak untuk memastikan timestamp pantulan.
2. Validasi ketersediaan dan kualitas bobot deteksi lapangan untuk jalur upload; bila tidak valid, jangan tampilkan IN/OUT, koordinat lapangan, atau speed sebagai hasil pasti.
3. Audit titik `trajectory_sample` pada video untuk menilai 58 deteksi bola dan mencari false positive/miss.
4. Ukur waktu setiap tahap pipeline, kemudian bandingkan opsi percepatan pada mesin yang menjalankan backend tanpa mengorbankan akurasi.
5. Pastikan ringkasan frontend membedakan durasi video, FPS sumber, waktu pemrosesan, dan throughput pemrosesan.
6. Pertahankan keterlacakan JSON ke klip dan frame sumber agar jumlah bounce, posisi kontak, serta kecepatan dapat diverifikasi.

Laporan ini mencatat hasil dan pekerjaan yang perlu divalidasi. Butir tindak lanjut bukan klaim bahwa perbaikan atau pengujian tersebut sudah dilakukan.
