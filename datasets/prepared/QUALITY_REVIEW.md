# Hasil pemeriksaan data tersedia

Tanggal: **4 Desember 2026 (Asia/Jakarta)**. Ruang lingkup: ekstraksi, integritas, decoding, manifest, split, loader, dan review visual terbatas. Tidak ada training atau pengukuran akurasi model.

## Ringkasan

| Data | Hasil |
| --- | --- |
| TrackNet | 19.835 gambar 1280×720 berhasil dibaca; satu label dikecualikan; 19.642 jendela tiga frame valid |
| Court Keypoints | 8.841 gambar 1280×720 berhasil dibaca; semua memiliki 14 titik finite; 230 gambar mempunyai setidaknya satu titik di luar bingkai |
| Mendeley | 472 video / 55.284 frame berhasil dibaca seluruhnya; 1920×1080, 59,94005994 FPS; checksum video dan empat CSV cocok |
| Pengujian | Delapan regression test lulus; pemeriksaan seluruh manifest serta enam percobaan loader (dua dataset × tiga split) lulus |

TrackNet diekstrak menjadi 19.931 file dan Court menjadi 8.843 file. Kedua ZIP asli dipertahankan; CRC hasil ekstraksi dan SHA-256 arsip ada pada [extraction_report.json](extraction_report.json). Pencarian ZIP dataset di proyek menemukan kedua arsip ini saja, di luar folder dependency/environment.

## Split akhir

| Dataset | Train | Validation | Test | Unit |
| --- | ---: | ---: | ---: | --- |
| TrackNet | 13.411 | 2.238 | 4.186 | Record gambar, sebelum pengecualian satu label train |
| Court Keypoints | 6.307 | 1.201 | 1.333 | Record gambar |
| Mendeley | 0 | 0 | 236 | Pukulan, masing-masing memiliki dua video |

TrackNet memakai 7/1/2 game. Court memiliki 498 ID video yang dikelompokkan menjadi 497 komponen setelah review; pembagiannya 347/74/76 komponen. Tidak ada kelompok sumber, hash piksel identik, atau dHash identik yang melintasi split akhir pada masing-masing dataset. Hal tersebut belum membuktikan pemisahan seluruh pertandingan/kamera, atau ketiadaan kemiripan yang tidak tertangkap dHash.

## Keputusan kualitas

1. **TrackNet `game8/Clip2/94`:** koordinat `(282,720)` berada di luar indeks piksel gambar 1280×720. Record tetap ada dengan `eligible=false`; jendela yang melibatkannya juga ditolak. CSV asli tidak diperbaiki secara spekulatif. Sebanyak 729 label tanpa posisi tetap `null`.
2. **Court:** split sumber berbagi 434 ID video antara train/validation. Pembagian lokal memakai kelompok sumber. Kandidat dHash `8iUbr7o5v2w_1800` dan `zVPe83ohIf4_2000` diperiksa langsung: papan skor Zverev/Gasquet, lapangan Montreal, dan sudut kameranya sama, sedangkan posisi pemain berbeda. Dua video tersebut digabung melalui konfigurasi `reviewed_group_links` dan split dihitung ulang. Label di luar bingkai tetap disimpan; training heatmap perlu masking yang sesuai.
3. **Mendeley:** 78 dari 236 pasangan memiliki jumlah frame/durasi berbeda. Tidak ada PTS hilang, urutan PTS tidak meningkat, atau ketidakcocokan jumlah frame hasil decode dengan metadata masing-masing video. Pasangan dengan durasi sama pun belum dianggap sinkron. Identitas pukulan dan waktu kontak perlu diverifikasi sebelum triangulasi atau evaluasi posisi kontak. Nomor pasangan tidak digeser berdasarkan durasi saja.
4. **IN/OUT dan kecepatan:** hanya lima baris jarak negatif. Jarak terhadap garis ganda bukan otomatis koordinat aplikasi atau keputusan single. Tidak ada label frame kontak maupun referensi km/jam; data ini belum mencukupi benchmark tujuh fitur.

## Review visual terbatas

Preview dapat dibuat ulang lewat generator dan `check_prepared.py`, tersimpan lokal pada `.cache/`:

- **TrackNet:** delapan frame, dua untuk setiap nilai visibility. Overlay posisi tampak berada pada area bola/jejak atau occlusion yang relevan; pada frame visibility 0 tidak digambar posisi. Pemeriksaan thumbnail tidak memvalidasi setiap piksel atau seluruh anotasi. ID sampel ada pada [ringkasan gambar](image_audit_summary.json).
- **Court:** delapan frame dari ID video berbeda. Urutan 14 overlay sesuai struktur baseline, garis single/double, garis servis, dan pusat servis pada contoh. Dua gambar kandidat dHash tambahan diperiksa untuk keputusan penggabungan di atas.
- **Mendeley:** delapan frame tengah, satu pasangan dari tiap kategori (shot 1). Side-view dan top-view berbeda sudut; indoor mempunyai banyak garis olahraga dan outdoor berpermukaan clay. Referensi garis dan skala harus ditentukan sebelum kalibrasi. Preview ini tidak memverifikasi kontak atau sinkronisasi. Daftar indeks frame ada pada [validation_report.json](validation_report.json).

## Batas kesiapan

TrackNet/Court siap secara teknis untuk baseline menggunakan loader yang disediakan, dengan pengecualian dan batas domain di atas; ketentuan dataset/bobot upstream tetap perlu dituntaskan. Mendeley disimpan sebagai kandidat evaluasi terpisah sambil menunggu anotasi kontak dan review pasangan. Rekaman HP dan referensi kecepatan terukur masih harus disediakan. Roboflow, OpenSportsLab, dan InOrOut tetap ditunda sesuai arahan pengguna.
