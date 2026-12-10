# Dataset dan model

Status lokal: **4 Desember 2026**. [Indeks](README.md) · [Task data](../tasks/01-persiapan-data.md).

Inventaris utama: [dataset_inventory.json](../datasets/dataset_inventory.json). Panduan unduhan: [README dataset](../datasets/README.md). Status tiga dataset yang belum tersedia tetap **ditunda atas permintaan pengguna**; dokumentasi ini tidak memulai unduhan baru.

## Inventaris dan keterkaitan fitur

| Dataset | Kondisi lokal | Fitur yang didukung | Batas penting |
| --- | --- | --- | --- |
| TrackNet Tennis | ZIP tersedia; 19.835 JPG, 95 CSV | F01 deteksi, F02 tracking, kandidat analisis temporal | Data broadcast; belum bukti performa kamera HP |
| Tennis Court Keypoints | ZIP tersedia; 8.841 PNG, 2 JSON | F05 deteksi court, F06 kalibrasi | Model court belum terintegrasi |
| Mendeley Tennis Shot v4 | Lengkap; 472 MP4 + 4 CSV, 2.601.104.000 byte | Evaluasi F03 posisi jatuh dan F07 IN/OUT | Koordinat jarak garis, bukan label piksel/waktu kontak; kelas luar sangat sedikit |
| Tennis Ball Detection — Roboflow v1 | Belum diunduh; ditunda | Kandidat fine-tuning F01 | Akses akun/API key diperlukan pada jalur unduh yang diperiksa |
| OpenSportsLab Tennis Localization | Belum diunduh; ditunda | Kandidat event bounce F03 | Gated; timestamp event tidak sama dengan koordinat kontak |
| InOrOut | Belum diunduh; ditunda | Data pendukung F07 | Tautan sumber gagal diakses dan ketentuan dataset belum jelas |

## Bukti pemeriksaan lokal

### TrackNet

[Audit arsip](../datasets/existing_dataset_audit.json) mencatat CRC ZIP lolos, 19.835 baris anotasi cocok dengan gambar, dan tidak ada gambar yang kehilangan anotasi. Kolomnya: `file name`, `visibility`, `x-coordinate`, `y-coordinate`, `status`.

Ada 729 baris dengan `visibility=0` dan koordinat/status kosong; loader mempertahankan posisi `null`. Readme di dalam arsip menjelaskan visibility 0 di luar gambar, 1 jelas, 2 sulit dikenali, 3 terhalang; status 0 terbang, 1 dipukul, 2 memantul. Status 2 belum memverifikasi waktu kontak fisik secara presisi. Untuk motion blur, koordinat menunjuk posisi terakhir jejak bola. Sumber menyebut 19.842 frame, sedangkan jumlah aktual arsip adalah 19.835; inventaris menggunakan jumlah lokal terverifikasi.

Arsip ada di `datasets/tracknet/Dataset.zip`, hasil ekstraksi di `datasets/tracknet/raw_data/`. [Panduan persiapan](../datasets/prepared/README.md) menjelaskan manifest, split per game, dan loader tiga frame. Timestamp diturunkan dari indeks frame / 30 FPS menurut Readme sumber, bukan timestamp kamera asli.

### Court Keypoints

Arsip `datasets/court_keypoints/tennis_court_det_dataset.zip` lolos CRC. `data_train.json` berisi 6.630 record dan `data_val.json` berisi 2.211 record. Setiap record memiliki `id`, `metric`, dan 14 pasangan `kps`; semua memiliki gambar terkait.

Tidak ditemukan ID gambar yang sama antar split sumber, tetapi **434 ID video sumber muncul pada keduanya**, dari total 498 ID video. Generator menggabungkan daftar anotasi sumber lalu membagi berdasarkan ID video dan kelompok gambar identik. Video berbeda belum menjamin pertandingan atau kamera berbeda; kemiripan tetap dicatat untuk review.

Urutan 14 titik dipetakan pada [konfigurasi](../datasets/preparation_config.json) berdasarkan geometri sumber. Untuk empat sudut single yang sesuai urutan runtime gunakan `[4,6,7,5]`; sudut double berurutan keliling adalah `[0,1,3,2]`. Keypoint di luar gambar dipertahankan tanpa clamping dan harus dipertimbangkan dalam masking target model.

### Mendeley v4

Seluruh file berada di `datasets/landing_points/raw_data/`. [Manifest sumber](../datasets/landing_points/source_manifest.json) menyimpan ukuran dan SHA-256. [Laporan unduhan](../datasets/landing_points/download_inventory.json) mencatat 476/476 file terverifikasi, tanpa sisa atau error.

| Kelompok | Anotasi pukulan | Side-view | Top-view | Baris dengan jarak negatif |
| --- | ---: | ---: | ---: | ---: |
| Indoor Cross-court | 99 | 99 | 99 | 5 |
| Indoor Straight | 99 | 99 | 99 | 0 |
| Outdoor Cross-court | 20 | 20 | 20 | 0 |
| Outdoor Straight | 18 | 18 | 18 | 0 |
| Total | 236 | 236 | 236 | 5 |

CSV berisi `Index`, `To-Closest-Doubles-Sideline-Distance (m)`, dan `To-Baseline-Distance (m)`. Nilai negatif menyatakan luar menurut deskripsi sumber. Data ini bukan XY berpusat pada net seperti kode backend; konversi membutuhkan orientasi dan pemetaan garis yang jelas.

[Audit anotasi](../datasets/landing_points/annotation_audit.json) menemukan indeks pasangan video sesuai dengan CSV. [Audit media](../datasets/prepared/video_audit_summary.json) kemudian berhasil membaca seluruh 472 video / 55.284 frame: 1920×1080, sekitar 59,94 FPS, tanpa kegagalan decode, checksum, urutan PTS, atau jumlah frame terhadap metadata stream. Checksum keempat CSV juga diverifikasi ulang.

**78 pasangan** memiliki jumlah frame/durasi berbeda antar view. Identitas indeks tidak membuktikan sinkronisasi atau kesamaan pukulan secara visual; jangan melakukan triangulasi berdasarkan indeks frame yang sama atau menggeser pasangan secara otomatis. Seluruh 236 record disimpan sebagai kandidat evaluasi (`test`), dengan kedua view selalu bersama; penggunaan multi-view tetap menunggu pemeriksaan kontak dan pasangan.

Hanya 5 dari 236 anotasi berjarak negatif, sehingga jangan menilainya sebagai benchmark IN/OUT seimbang. Nama file sumber yang tidak konsisten, termasuk `Outdoot`, dipertahankan; gunakan hierarki folder dan manifest untuk identitas data, bukan hanya prefix filename.

## Asal dan deklarasi lisensi

Tabel ini merekam keterangan sumber/inventaris yang sudah diperiksa, bukan keputusan bahwa semua hak penggunaan telah tuntas.

| Sumber | Keterangan yang tercatat |
| --- | --- |
| [TrackNet](https://github.com/yastrebksv/TrackNet) | Lisensi dataset eksplisit belum ditemukan pada README/daftar file yang diperiksa |
| [Court Keypoints](https://huggingface.co/datasets/Gholamreza/tennis_court_keypoints_dataset) | Re-upload menyatakan MIT; ketentuan dataset pada sumber asli masih perlu dipastikan |
| [Mendeley v4](https://data.mendeley.com/datasets/75m8vz7jr2/4) | CC BY 4.0; DOI `10.17632/75m8vz7jr2.4` |
| [Roboflow](https://universe.roboflow.com/teniss/tennis-ball-detection-rujjm-31q69) | Sumber menyatakan CC BY 4.0; angka 5.743 gambar belum diverifikasi lokal |
| [OpenSportsLab](https://huggingface.co/datasets/OpenSportsLab/OSL-loc-tennis-public) | Sumber menyatakan AGPL-3.0 dan akses gated; data di branch `swing-data` |
| [InOrOut](https://github.com/SamPusegaonkar/InOrOut) | Lisensi dataset belum dinyatakan di README; dua ID Drive mengembalikan 404 saat pemeriksaan tanpa autentikasi |

Untuk OpenSportsLab, angka 3.445 klip/33.791 event berasal dari metadata sumber, belum dari pemeriksaan file lokal. InOrOut menyebut sekitar 7.700 gambar dari 15 stadion; jumlahnya juga belum diverifikasi lokal.

## Bobot dan kesiapan eksperimen

Upload dan live kini memakai engine serta model bola/bounce bersama. Bounce default menunjuk model CatBoost yang dilatih hanya dengan game split `train`, dengan threshold 0,35 dipilih pada game4 validation. Model pretrained lama menjadi fallback. TrackNet dan court detector yang tersedia tetap pretrained; deteksi court pada video HP potret yang diperiksa gagal 0/5 sampel, jadi IN/OUT dan speed sengaja tetap tidak diketahui untuk klip tersebut.

Evaluasi bobot pretrained pada split uji TrackNet (game2 + game5) tercatat di [laporan 02](../tasks/report/02-evaluasi-deteksi-bola-dan-pantulan.md). Hasilnya tidak dapat dipakai sebagai bukti generalisasi. Script training TrackNet asli menggabungkan frame semua game lalu mengacaknya sebelum dibagi 70/30, dan model pantulan juga memakai semua game. Split proyek per game baru bermakna untuk model yang dilatih ulang dengan split tersebut, atau untuk data baru seperti rekaman kamera HP. Untuk pantulan sudah ada pengukuran tanpa kebocoran: CatBoost yang dilatih ulang hanya pada game `train`, dengan threshold dipilih pada game4, mencapai F1 87,6% pada game2/game5 dengan posisi label.

Target pengelolaan model: catat asal bobot, checksum, arsitektur, input shape, class mapping, preprocessing, versi dependency, dataset/split, serta metrik evaluasi. Pemisahan `models/pretrained/` dan `models/trained/` masih berupa usulan; jangan menganggap folder tersebut sudah menjadi kontrak runtime.

## Data yang masih diperlukan untuk validasi

- Video kamera HP dengan sudut, resolusi, pencahayaan, dan FPS yang mendekati penggunaan sebenarnya.
- Ground truth waktu/posisi kontak, khususnya dekat batas garis.
- Pembanding kecepatan yang terukur untuk menguji estimasi km/jam.
- Split berdasarkan video/pertandingan/kamera; dua pandangan dari pukulan yang sama ditempatkan pada split yang sama.

Panduan preprocessing, batas split lokal, dan pemakaian loader: [data untuk eksperimen](../datasets/prepared/README.md). Atribusi sumber dan perubahan turunan: [ATTRIBUTION.md](../datasets/ATTRIBUTION.md).

Lolos checksum membuktikan konsistensi transfer dengan sumber. Akurasi label, kesesuaian domain, dan kelayakan untuk setiap fitur tetap perlu dinilai melalui task D04–D06 dan V01–V03.
