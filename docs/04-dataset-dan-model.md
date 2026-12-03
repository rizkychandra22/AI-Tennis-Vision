# Dataset dan model

Status lokal: **3 Desember 2026**. [Indeks](README.md) · [Task data](../tasks/01-persiapan-data.md).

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

Ada 729 baris dengan `visibility=0` dan koordinat/status kosong. Ini sesuai penanganan pada script sumber yang mengabaikan koordinat untuk frame tersebut; jangan mengubahnya menjadi posisi bola `(0,0)` yang dianggap terdeteksi. Arti label status perlu diperiksa sebelum menjadikannya label kontak.

Arsip ada di `datasets/tracknet/Dataset.zip`. Ekstraksi, pembentukan split untuk eksperimen proyek, dan validasi visual belum dinyatakan selesai.

### Court Keypoints

Arsip `datasets/court_keypoints/tennis_court_det_dataset.zip` lolos CRC. `data_train.json` berisi 6.630 record dan `data_val.json` berisi 2.211 record. Setiap record memiliki `id`, `metric`, dan 14 pasangan `kps`; semua memiliki gambar terkait.

Tidak ditemukan ID gambar yang sama antar split pada audit. Ini **belum membuktikan** pemisahan berdasarkan pertandingan/kamera atau absennya gambar yang sangat mirip. Definisi urutan 14 titik harus dipetakan ke referensi geometri sebelum integrasi model.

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

[Audit anotasi](../datasets/landing_points/annotation_audit.json) menemukan indeks pasangan video sesuai dengan CSV. Audit tersebut belum memverifikasi sinkronisasi frame, titik kontak secara visual, atau decoding seluruh video. Hanya 5 dari 236 anotasi berjarak negatif, sehingga jangan menilainya sebagai benchmark IN/OUT seimbang. Nama file sumber yang tidak konsisten, termasuk `Outdoot`, dipertahankan; gunakan hierarki folder dan manifest untuk identitas data, bukan hanya prefix filename.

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

`yolov8n.pt`, `tracknet.pt`, dan `ctb_regr_bounce.cbm` ada pada `models/`. Hanya YOLO yang menjadi jalur model runtime saat ini. Tidak ada hasil fine-tuning atau benchmark proyek yang dinyatakan selesai.

Target pengelolaan model: catat asal bobot, checksum, arsitektur, input shape, class mapping, preprocessing, versi dependency, dataset/split, serta metrik evaluasi. Pemisahan `models/pretrained/` dan `models/trained/` masih berupa usulan; jangan menganggap folder tersebut sudah menjadi kontrak runtime.

## Data yang masih diperlukan untuk validasi

- Video kamera HP dengan sudut, resolusi, pencahayaan, dan FPS yang mendekati penggunaan sebenarnya.
- Ground truth waktu/posisi kontak, khususnya dekat batas garis.
- Pembanding kecepatan yang terukur untuk menguji estimasi km/jam.
- Split berdasarkan video/pertandingan/kamera; dua pandangan dari pukulan yang sama ditempatkan pada split yang sama.

Lolos checksum membuktikan konsistensi transfer dengan sumber. Akurasi label, kesesuaian domain, dan kelayakan untuk setiap fitur tetap perlu dinilai melalui task D04–D06 dan V01–V03.
