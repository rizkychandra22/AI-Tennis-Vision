# Laporan Uji Video Kamera HP — `test-up-01.mp4`

Tanggal: **7 Desember 2026**  
Penyusun: **Prima Pratama** (jalur video rekaman/upload)  
Ruang lingkup: uji pertama jalur upload pada video di luar dataset TrackNet. Video tidak berlabel, sehingga penilaian dilakukan secara visual. Satu klip 2 detik tidak cukup untuk klaim statistik; laporan ini mencatat contoh kegagalan dan penyebabnya (V03).

## Ringkasan

Pada video ini, jalur upload belum menghasilkan analisis yang dapat dipercaya:

- Lapangan tidak terdeteksi otomatis.
- Bola hanya terdeteksi pada 30 dari 61 frame, termasuk deteksi palsu pada benda diam.
- Tidak ada pantulan yang terdeteksi.

Penyebab utama:

- Video berformat potret, sedangkan model dilatih dengan video siaran landscape 16:9.
- Video terkompresi WhatsApp.
- Lapangan tidak terlihat utuh dalam frame.

Pantulan "OUT, 6,1 km/jam" pada [laporan 01](01-analisis-hasil-upload.md) kemungkinan besar bukan pantulan bola, melainkan deteksi benda diam ditambah extrapolasi `BallTracker` lama.

## Data dan cara uji

| Item | Nilai |
| --- | --- |
| Video | `test-up-01.mp4`, versi yang diteruskan lewat WhatsApp; file asli belum diterima |
| Format | 576 × 1024 (potret), 29,5 fps, 61 frame (2,07 detik), 292 KB |
| Adegan | Pertandingan ganda (4 pemain), lapangan hijau dengan area luar merah, kamera tinggi di belakang baseline dekat |
| Kode | `development` 51ca2e9 + [`tools/run_video.py`](../../tools/run_video.py) |
| Bobot | Sama dengan [laporan 02](02-evaluasi-deteksi-bola-dan-pantulan.md) (SHA-256 TrackNet `c735bc1a…`, court `09aa8c43…`, CatBoost `f525c96b…`) |
| Mesin | CPU lingkungan pengembangan (cloud), TrackNet backend torch; waktu proses tidak mewakili laptop |

```
python tools\run_video.py <video> --overlay --backend torch
```

## Hasil jalur upload apa adanya

| Item | Hasil |
| --- | --- |
| Kalibrasi | `default_perspective`; court terdeteksi pada 0 dari 5 frame sampel |
| Bola | 30 dari 61 frame mendapat posisi |
| Pantulan | 0 |
| Waktu proses | 142 detik; 104 detik di antaranya deteksi bola |

Perbandingan dengan laporan 01 (sebelum PR #5, tanpa bobot court):

- Saat itu tercatat 58 dari 61 frame berbola. Selisih 28 frame kemungkinan besar berasal dari extrapolasi `BallTracker`.
- Saat itu tercatat satu pantulan OUT 6,1 km/jam pada 1,59 detik (sekitar frame 47). Pada frame 41–49, posisi yang diberikan TrackNet berkumpul di sekitar piksel (495–508, 229–240) dekat pagar kanan atas, yaitu benda diam. Pantulan tersebut kemungkinan besar berasal dari titik-titik ini.

## Eksperimen input (tanpa mengubah kode backend)

### Bola

| Cara memasukkan frame ke TrackNet (640 × 360) | Frame dengan posisi |
| --- | --- |
| Diregangkan langsung (perilaku sekarang) | 30 / 61 |
| Letterbox: ditambah bingkai hitam menjadi 16:9 | 20 / 61 |
| Potongan 16:9 bagian atas (y 250–574), tanpa skala vertikal | 34 / 61 |
| Potongan 16:9 bagian bawah (y 600–924) | 6 / 61 |

Pemeriksaan visual:

- Segmen bola terbang dari pemain dekat ke pojok kanan jauh (sekitar frame 5–25) terbaca pada semua cara. Segmen paling utuh ada pada potongan atas (frame 9–25 berurutan).
- Deteksi palsu pada benda diam muncul di semua cara: di dekat pagar kanan atas, dan pada benda putih di area merah belakang (potongan atas, frame 4–7 dan 31–41).
- Letterbox menjaga bentuk bola tetapi memperkecilnya (skala 0,35× ke segala arah), dan jumlah deteksi turun.

### Lapangan

- Diregangkan langsung: 0 dari 5 frame.
- Letterbox: 5 dari 5 frame terdeteksi, tetapi tidak stabil. Error konsistensi 17,5–41,8 px per frame, dan pojok berpindah hingga 342 px antar frame. Salah satu pojok median jatuh di ketinggian garis servis, sehingga kemungkinan baseline dan garis servis tertukar. Hasil seperti ini akan ditolak oleh batas `VIDEO_COURT_MAX_JITTER_PX`, dan memang seharusnya ditolak.
- Pojok kiri dekat lapangan berada di luar frame, sehingga empat pojok singles tidak semuanya terlihat.

## Temuan

1. **Orientasi potret.** TrackNet dan court detector dilatih dengan video siaran 16:9. Video potret yang diregangkan ke 640 × 360 menyusut 0,35× secara vertikal, sehingga bola menjadi pipih. Letterbox membuat bola terlalu kecil.
2. **Kompresi WhatsApp.** Bitrate sekitar 1,1 Mbps. Bola yang hanya beberapa piksel menjadi kabur.
3. **Lapangan tidak utuh.** Kalibrasi otomatis dan kalibrasi manual empat pojok membutuhkan keempat pojok singles terlihat.
4. **Pertandingan ganda.** IN/OUT selalu memakai pojok singles (`SINGLES_IDX`). Pada permainan ganda, bola di lorong ganda akan dihitung OUT. Diperlukan keputusan mode tunggal/ganda.
5. **Deteksi palsu pada benda diam.** TrackNet memberi posisi pada objek yang tidak bergerak selama beberapa frame. Filter berbasis gerak dapat dipertimbangkan setelah diuji pada lebih dari satu video.
6. **Kalibrasi tebakan menghasilkan angka yang tampak pasti.** Laporan 01 menampilkan OUT dan 6,1 km/jam dari perspektif tebakan. Ini mendukung usulan agar koordinat lapangan, IN/OUT, dan kecepatan bernilai `null` saat kalibrasi tidak valid.

## Rekomendasi perekaman untuk uji berikutnya

- Rekam **landscape** (horizontal), minimal 720p, minimal 30 fps.
- HP diam (tripod atau disandarkan), dari belakang baseline dan setinggi mungkin.
- Seluruh lapangan terlihat, termasuk kedua baseline dan keempat pojok.
- Kirim **file asli** (WhatsApp sebagai dokumen, Google Drive, atau kabel), bukan video WhatsApp biasa.
- Catat apakah permainan tunggal atau ganda.

## Tindak lanjut

1. Uji ulang dengan video landscape berkualitas asli sesuai rekomendasi di atas.
2. Beri label manual posisi bola dan pantulan pada beberapa klip HP, agar V03 punya angka, bukan hanya penilaian visual.
3. Putuskan mode tunggal/ganda untuk IN/OUT (keputusan tim).
4. Filter benda diam dan penanganan video potret (letterbox untuk court, potongan untuk bola) baru diputuskan setelah ada video kedua.

Laporan ini mencatat hasil pengamatan. Tindak lanjut di atas belum dikerjakan.
