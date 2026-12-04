# Sumber dan atribusi dataset lokal

Dicatat pada 4 Desember 2026. Dokumen ini mencatat asal data; ketentuan yang belum jelas tetap terbuka pada D06. Dataset dan bobot tidak disertakan dalam Git.

## Mendeley Tennis Shot, versi 4

Kalin Guanlun Lai, Hsu-Chun Huang, Shang-Yi Lin, Wei-Ting Lin, dan Kawuu Weicheng Lin (2024). *Tennis Shot Side-View and Top-View Data Set for Player Analysis in Tennis*. Mendeley Data, V4. [DOI: 10.17632/75m8vz7jr2.4](https://doi.org/10.17632/75m8vz7jr2.4).

[Halaman sumber](https://data.mendeley.com/datasets/75m8vz7jr2/4) menyatakan **CC BY 4.0**, dengan [teks lisensi](https://creativecommons.org/licenses/by/4.0/). Data asli dipertahankan. Turunan lokal berupa manifest pasangan, hasil audit decoding/checksum, dan penetapan subset evaluasi. Tidak ada perubahan label sumber, anotasi kontak baru, atau dukungan yang dinyatakan oleh pembuat dataset terhadap proyek ini.

## TrackNet

Arsip frame/anotasi dan bobot diperoleh melalui [repository yastrebksv/TrackNet](https://github.com/yastrebksv/TrackNet). Dokumentasi anotasi tersimpan di `tracknet/raw_data/Dataset/Readme.docx`; identitas arsip dicatat melalui SHA-256 pada [laporan ekstraksi](prepared/extraction_report.json).

Turunan lokal: split per `game`, manifest tiga frame berurutan, normalisasi koordinat dan preprocessing BGR. Frame dan CSV asli tidak diubah. Ketentuan eksplisit dataset serta bobot masih perlu dikonfirmasi pada sumber; keberadaan unduhan publik bukan penetapan lisensi baru.

## Tennis Court Keypoints

Unduhan melalui [re-upload Gholamreza](https://huggingface.co/datasets/Gholamreza/tennis_court_keypoints_dataset); sumber yang dirujuk adalah [yastrebksv/TennisCourtDetector](https://github.com/yastrebksv/TennisCourtDetector). Urutan keypoint dipetakan berdasarkan [court_reference.py](https://github.com/yastrebksv/TennisCourtDetector/blob/main/court_reference.py).

Re-upload menyatakan MIT; ketentuan dataset asli tetap belum dikonfirmasi. Turunan lokal: penggabungan daftar train/validation sumber lalu pembentukan split berdasarkan ID video, tanpa mengubah gambar atau keypoint. SHA-256 arsip dan peta split disimpan di `prepared/`.

## Sumber yang ditunda

Roboflow, OpenSportsLab, dan InOrOut belum digunakan. Deklarasi sumber dicatat pada [inventaris](dataset_inventory.json); atribusi final disesuaikan dengan artefak yang benar-benar diunduh dan dipilih nanti.
