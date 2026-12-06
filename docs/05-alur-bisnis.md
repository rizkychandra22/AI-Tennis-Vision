# Alur bisnis kerja sistem

Tanggal acuan: **3 Desember 2026**. [Indeks](README.md) · [Kontrak aktif](06-kontrak-api.md).

## Pelaku dan tujuan

Pengguna menyediakan rekaman atau kamera, menyiapkan kalibrasi, lalu membaca hasil analisis. Backend mengolah media dan menghasilkan data; frontend menampilkan status dan hasil. Pengembang/operator menyiapkan model, memeriksa kualitas data, dan menjalankan evaluasi. Peran tersebut menjelaskan tanggung jawab; sistem akun/role belum diimplementasikan.

## Alur upload saat ini

1. Client mengirim file dan, bila tersedia, empat sudut kalibrasi ke `POST /api/v1/analysis/analyze`.
2. API memeriksa ekstensi dan mencoba membaca JSON sudut. Kalibrasi yang tidak dapat diparse bisa diabaikan secara diam-diam.
3. File disimpan dengan nama UUID. Pemrosesan seluruh video dijalankan langsung selama request berlangsung.
4. Service membaca metadata video, membuat court dari sudut atau perspektif perkiraan, kemudian menjalankan deteksi/tracking frame demi frame.
5. Setelah video dibaca, service mencari kandidat bounce pada lintasan, menghitung koordinat court, IN/OUT, dan kecepatan.
6. Service membuat ringkasan dan mencoba menyimpan hasil JSON. Respons dikirim setelah pemrosesan selesai.
7. Client dapat membaca ulang hasil memakai `video_id`. Belum ada endpoint daftar riwayat atau video hasil beranotasi.

```mermaid
sequenceDiagram
    actor U as Pengguna atau client
    participant A as API analysis
    participant V as VideoService
    participant S as AnalysisService
    U->>A: Upload file dan sudut opsional
    A->>A: Simpan input
    A->>V: process_video
    V->>V: Decode, tracking, bounce, metrik
    V->>S: Simpan JSON dan cache
    V-->>A: VideoAnalysisResponse
    A-->>U: Hasil lengkap
    U->>A: GET result berdasarkan video_id
    A->>S: Baca cache atau JSON
    A-->>U: Hasil atau 404
```

Ini adalah alur backend aktif. UI upload saat ini masih memanggil alert sehingga belum menjalankan urutan tersebut. Kecepatan fallback acak dan perspektif perkiraan juga masih ada pada hasil backend; lihat B01 dan B03.

## Alur analisis yang dituju

```mermaid
flowchart TD
    Input[Video dan timestamp sumber] --> Valid{Media valid?}
    Valid -- Tidak --> Reject[Tolak dengan alasan]
    Valid -- Ya --> Court[Deteksi court atau pilih sudut manual]
    Court --> Cal{Kalibrasi memenuhi kualitas?}
    Cal -- Tidak --> Recal[Minta kalibrasi ulang atau tandai metrik tidak tersedia]
    Cal -- Ya --> Track[Deteksi dan tracking bola]
    Track --> Contact{Ada bukti kontak yang cukup?}
    Contact -- Tidak --> Uncertain[Catat kandidat dan ketidakpastian]
    Contact -- Ya --> Landing[Waktu dan koordinat kontak]
    Landing --> Decision[IN/OUT sesuai mode lapangan]
    Track --> Speed[Estimasi kecepatan sesuai definisi yang disepakati]
    Decision --> Result[Hasil dengan provenance dan kualitas]
    Speed --> Result
    Uncertain --> Result
    Result --> Save[Simpan dan tampilkan]
```

Bagian validasi kualitas, ketidakpastian, provenance, dan mode permainan pada diagram adalah target. Schema sekarang belum mempunyai status keputusan tidak pasti. Kalibrasi yang gagal tidak boleh disamarkan menjadi hasil terukur pada implementasi target.

## Kalibrasi

Court Detection mencari garis/keypoint pada gambar. Court Calibration menghitung pemetaan piksel ke bidang lapangan. Kedua proses berbeda dan saling melengkapi.

Target alurnya: pilih frame representatif → deteksi/sesuaikan titik → tentukan mode lapangan → validasi urutan, geometri, dan error pemetaan → simpan identitas kalibrasi untuk sumber tersebut. Perubahan kamera atau ukuran frame perlu dievaluasi untuk kalibrasi ulang. Kode sekarang hanya menerima empat sudut dan belum menyimpan versi kalibrasi.

## Live saat ini dan target

WebSocket membuat metadata sesi dan menginisialisasi state vision terpisah, lalu mengirim event `session_started` berisi ID sesi. JPEG biner diproses dengan pipeline, counter, dan lintasan sesi itu; telemetry juga menyertakan ID tersebut. Kalibrasi melalui WebSocket melekat pada koneksi. REST kalibrasi memerlukan session ID yang aktif. Disconnect atau shutdown melepaskan state live.

Target live: setiap sesi memiliki tracker, kalibrasi, timestamp sumber, buffer, dan lifecycle sendiri. Saat pemrosesan tertinggal, kebijakan antrean/drop frame harus mempertahankan arti waktu. Reconnect tidak boleh mencampur lintasan sesi lama dan sesi baru. Penghentian sesi harus melepaskan resource dan, jika disepakati, menyimpan ringkasan.

WebRTC baru menghasilkan SDP answer; belum membaca track dan belum menghasilkan analisis lewat transport itu. RTSP masih merupakan rencana UI, belum alur backend yang tersedia.

## Penanganan kondisi bisnis

| Kondisi | Target respons | Kekurangan sekarang |
| --- | --- | --- |
| Format/media tidak valid | Tolak sebelum analisis, jelaskan penyebab | Validasi dominan berdasarkan ekstensi; error decode menjadi 500 |
| Bola tidak terlihat | Tandai kehilangan deteksi; prediksi dibatasi | Extrapolation dapat berlanjut terus |
| Sudut tidak valid | Minta perbaikan kalibrasi | Bisa dilaporkan berhasil atau diganti perspektif default |
| Kontak tidak dapat ditentukan | Simpan kandidat tanpa keputusan pasti | Schema hanya memiliki boolean `is_in` pada bounce |
| Data kecepatan tidak cukup | Nilai tidak tersedia dengan alasan | Nilai rendah diganti angka acak |
| Tidak ada bounce | Hasil kosong dengan penjelasan yang sesuai | Ringkasan nol belum membedakan tidak ada kejadian dari kegagalan deteksi |
| Penyimpanan gagal | Nyatakan hasil belum tersimpan secara andal | Error disk hanya dicetak |
| Dua kamera aktif | State dan kalibrasi terpisah | Pipeline global mencampur state |

Untuk pekerjaan video asynchronous, status `queued → processing → completed/failed` adalah **usulan**, bukan status endpoint sekarang. Mekanisme pembatalan dan retry akan diputuskan dalam I03. Pengerjaan alur target dicatat pada [task integrasi](../tasks/04-integrasi-aplikasi.md).
