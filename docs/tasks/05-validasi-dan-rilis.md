# 05 — Validasi dan kesiapan rilis

[Indeks tasks](README.md) · [Ketentuan proyek](../docs/01-ketentuan-proyek.md). Status: **belum selesai**. Belum ada klaim akurasi atau kesiapan produksi yang disetujui.

## V01 — Sepakati skenario dan kriteria penerimaan

Prioritas: P1. Dependensi: kebutuhan client; dapat dimulai sebelum model selesai.

- [ ] Tetapkan mode tunggal/ganda, servis/rally yang dicakup, serta definisi kecepatan.
- [ ] Tentukan kamera, posisi pemasangan, resolusi/FPS, perangkat komputasi, dan kondisi lapangan.
- [ ] Sepakati metrik dan ambang penerimaan untuk ketujuh fitur serta latensi end-to-end.
- [ ] Tentukan cara menampilkan hasil tidak pasti dan kegagalan kalibrasi/deteksi.
- [ ] Catat batas upload, retensi, dan kebutuhan akses hasil.

Kriteria selesai: kriteria terukur ditinjau/disepakati dan dicatat. Tidak mengisi angka akurasi atau latensi buatan agar checklist terlihat lengkap.

## V02 — Pengujian komponen dan integrasi

Prioritas: P1. Dependensi: task B/I/M terkait; dilaksanakan bersama implementasi, bukan hanya di akhir.

- [ ] Uji kehilangan deteksi, extrapolation, bounce palsu, dan frame gap.
- [ ] Uji homografi valid/degenerat dan kasus batas IN/OUT.
- [ ] Uji data kecepatan kurang, timestamp tidak valid, serta variasi FPS.
- [ ] Uji input media rusak, kegagalan simpan, dan baca hasil setelah restart.
- [ ] Uji dua sesi live, disconnect/reconnect, serta analisis video panjang bersamaan.
- [ ] Uji kontrak API/frontend untuk keberhasilan, data kosong, dan error.

Kriteria selesai: regresi utama mempunyai uji yang memeriksa perilaku dan gagal jika masalah muncul kembali. Lokasi test, perintah, dan hasil eksekusi dicatat; pemeriksaan sintaks saja tidak dianggap cukup.

## V03 — Evaluasi model dan sistem pada data terpisah

Prioritas: P1. Dependensi: D04–D06, M01–M06, V01.

Status: **dimulai**. Uji pertama pada video kamera HP (`test-up-01`, versi WhatsApp, tanpa label) tercatat pada [laporan 03](report/03-uji-video-hp-test-up-01.md). Kalibrasi otomatis gagal dan deteksi bola hanya parsial; penyebabnya adalah format potret, kompresi, dan lapangan yang tidak utuh dalam frame. Belum ada video HP berlabel, sehingga belum ada angka evaluasi. Pengukuran pada split uji TrackNet ada di [laporan 02](report/02-evaluasi-deteksi-bola-dan-pantulan.md).

| Area | Bukti evaluasi yang perlu tersedia |
| --- | --- |
| Deteksi/tracking | Precision/recall, error posisi, kehilangan lintasan, dan skenario occlusion/blur |
| Court/kalibrasi | Error keypoint dan pemetaan pada titik referensi yang terpisah |
| Landing | Error waktu/frame kontak dan error posisi kontak |
| Kecepatan | Error terhadap pengukuran pembanding, bias, dan batas validitas |
| IN/OUT | Confusion matrix, false-IN/false-OUT, distribusi kelas, dan kasus dekat garis |
| Kinerja | Waktu inferensi, latensi end-to-end, throughput/frame drop, resource, dan kondisi perangkat |

- [ ] Bekukan split evaluasi sebelum pemilihan parameter akhir.
- [ ] Laporkan baseline dan model terpilih dengan konfigurasi/perangkat yang sama atau jelaskan perbedaannya.
- [ ] Evaluasi video kamera HP yang tidak dipakai tuning.
- [ ] Sertakan contoh kegagalan dan hasil tidak pasti, bukan hanya contoh berhasil.
- [ ] Bandingkan hasil dengan ambang V01 dan catat fitur yang belum memenuhi target.

Kriteria selesai: laporan dapat direproduksi dan mendukung klaim per fitur. Lima anotasi negatif Mendeley tidak cukup dijadikan dasar klaim umum tentang semua keputusan OUT.

## V04 — Persiapan rilis dan serah terima

Prioritas: P2 setelah fungsi utama memenuhi penerimaan. Dependensi: V01–V03 dan keputusan deployment.

- [ ] Kunci environment yang sudah diuji serta versi model/dataset/config yang digunakan.
- [ ] Dokumentasikan startup, health, penghentian, penanganan kegagalan, dan pemulihan hasil.
- [ ] Pastikan kebijakan akses, origin, retensi, dan resource sesuai keputusan produk.
- [ ] Siapkan catatan batas penggunaan, atribusi sumber, serta hasil penerimaan client.
- [ ] Perbarui docs/tasks dan siapkan versi yang dapat ditinjau sebelum rilis.

Kriteria selesai: paket yang akan dirilis sesuai hasil pengujian, mempunyai prosedur operasional, dan memperoleh keputusan rilis yang diperlukan. Task ini tidak mengizinkan publikasi/deployment otomatis hanya karena dokumennya sudah dibuat.
