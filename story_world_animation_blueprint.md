# CYBERQUEST AI — BLUEPRINT PENGEMBANGAN CERITA, DUNIA PERMAINAN & ANIMASI
## Rancang Bangun Game Investigasi Keamanan Siber Adaptif Berbasis Narasi Interaktif

**Dokumen Versi:** 1.0 — Architecture & Design Blueprint  
**Tanggal:** 10 November 2026  
**Status Rekayasa:** Conceptual Blueprint & Specification (No Production Code Changed)  
**Branch Referensi:** `adaptive-ml` | **Commit Acuan:** `b1940f1`  

---

## DAFTAR ISI
1. [Ringkasan Kondisi Game Saat Ini (Audit Repository Aktual)](#1-ringkasan-kondisi-game-saat-ini)
2. [Inventaris Denah, Ruangan & Aset Visual Aktual](#2-inventaris-denah-ruangan--aset-visual-aktual)
3. [World Design: Arsitektur Ekologi Kampus & Investigasi Virtual](#3-world-design)
4. [Main Storyline: "The Phantom Protocol: Insiden Ruang Siber SMA Pahoa"](#4-main-storyline)
5. [Rancangan Misi Kasus Q01–Q05 (Story, Context & Learning)](#5-rancangan-misi-kasus-q01q05)
6. [Daftar Karakter & Profil Psikologis/Visual](#6-daftar-karakter)
7. [Dialog Desain Natural & Interaktif](#7-dialog-desain-natural--interaktif)
8. [Storyboard Animasi Adegan Misi](#8-storyboard-animasi-adegan-misi)
9. [Rancangan & Redesain Halaman Game](#9-rancangan--redesain-halaman-game)
10. [Rekomendasi Teknologi Animasi](#10-rekomendasi-teknologi-animasi)
11. [Kebutuhan Aset Visual & Audio](#11-kebutuhan-aset-visual--audio)
12. [Integrasi Penuh dengan Arsitektur Machine Learning (BKT & TF-IDF)](#12-integrasi-dengan-machine-learning)
13. [Prioritas Implementasi Berdasarkan Tingkat Kepentingan](#13-prioritas-implementasi)
14. [Estimasi Kompleksitas & Rekomendasi Urutan Pengerjaan](#14-estimasi-kompleksitas)

---

## 1. RINGKASAN KONDISI GAME SAAT INI

Berdasarkan audit mendalam terhadap basis kode aktual per commit `b1940f1`, ditemukan pemetaan status antara fitur yang telah berfungsi penuh (*implemented*), fitur yang baru ada sebagian (*partial*), dan elemen yang masih berupa konsep (*conceptual*):

```
+-----------------------------------------------------------------------------------+
|                           CYBERQUEST AI MATURITY MATRIX                           |
+-----------------------------------------------------------------------------------+
| LAYER / SUBSISTEM          | IMPLEMENTASI REALITA (KODE AKTUAL)      | STATUS     |
+----------------------------+-----------------------------------------+------------+
| 1. Threat Intelligence     | TF-IDF + Logistic Regression (joblib)   | FULL       |
| 2. Player Intelligence     | SQLite Persistence, Session UUID, Lock  | FULL       |
| 3. BKT Foundation          | 4 Skills (sender, url, social, action)  | FULL       |
| 4. Adaptive Scenario       | Rule-based selection & Cold Start seq   | FULL       |
| 5. Evaluation & Pilot      | Pre/Post Test, CSV Export, LAN WSGI     | FULL       |
| 6. Denah Kampus (Map)      | Canvas 2.5D, POI Hotspots, Detail Modal | FULL/ROBUST|
| 7. Scene Investigasi       | Split-screen, Email simulator, Rubrik   | PARTIAL    |
| 8. Dialog Karakter         | 1 baris teks statis + 2 tombol lanjutan | PARTIAL    |
| 9. Animasi Karakter        | Avatar 1 gambar statis (student_andi)   | MINIMAL    |
| 10. Transisi Narasi        | Berpindah via URL redirect HTTP standar | CONCEPTUAL |
+-----------------------------------------------------------------------------------+
```

### Temuan Kunci Audit Frontend:
* **Halaman Peta Sekolah (`templates/school_map.html`):** Sangat kaya detail (1.200 baris kode). Menggunakan kanvas 2.5D fotorealistis (`campus_map_scene.png`), HUD kaca futuristik, pin kasus Q01–Q11, serta modal pop-up inspeksi ruangan yang memuat inventaris dan petunjuk bukti.
* **Halaman Investigasi (`templates/investigation.html`):** Membagi layar menjadi:
  * **Kiri:** Kartu karakter (menampilkan avatar Andi `student_andi.png` atau emoji 👩‍🏫 Ibu Ratna) dengan balon ucapan statis dan fitur tanya saksi sederhana (2 opsi tombol).
  * **Kanan:** Simulator gawai/tablet yang menampilkan email/dokumen pesan phishing.
  * **Bawah:** Panel seleksi bukti (checkbox E1–E5), konsultasi AI (TF-IDF), dan tombol aksi keputusan (A, B, C) beserta isian penalaran (*reasoning*).
* **Kelemahan Gameplay Saat Ini:** Pengalaman terasa seperti mengisi instrumen formulir investigasi digital. Karakter tidak bergerak, tidak ada pergantian ekspresi wajah, tidak ada gerak tubuh saat berbicara, dan tidak ada pengantar sinematik saat insiden terjadi di lokasi terkait.

---

## 2. INVENTARIS DENAH, RUANGAN & ASET VISUAL AKTUAL

Pemeriksaan direktori `static/images/rooms` dan `missions.json` membuktikan bahwa proyek telah memiliki koleksi foto area dan interior latar belakang beresolusi tinggi:

| Kode Ruang | Nama Ruang Fisik | Aset Overview | Aset Referensi / Interior | Misi Terkait |
|---|---|---|---|---|
| `classroom` | Ruang Kelas X | `classroom-overview.jpg` | `classroom-reference.jpg` | Q01 (Akun Andi Diretas) |
| `computer_lab` | Lab Komputer | `computer-lab-overview.jpg` | `computer-lab-reference.jpg` | Q02 (Malware Ransomware Lab) |
| `science_lab` | Lab IPA | `science-lab-overview.jpg` | `science-lab-reference.jpg` | Q03 (Data Penelitian Bocor) |
| `library` | Perpustakaan | *(tersedia)* | `library-interior.jpg` | Q04 (Data Anggota Digandakan) |
| `principal_office` | Ruang Administrasi | `administration-overview.jpg` | `administration-reference.jpg` | Q05 (Beasiswa Palsu Pak Danu) |
| `counseling` | Ruang Konseling / BK | *(tersedia)* | `counseling-reference.jpg` | Q06 (Kebocoran Catatan BK) |
| `sickbay` | Ruang UKS | *(tersedia)* | `sickbay-reference.jpg` | Q07 (Pemalsuan Rekam Medis) |
| `parking` | Area Parkir | `parking-overview.jpg` | `parking-reference.jpg` | Q08 (Pembobolan Tiket Parkir) |
| `mosque` | Masjid Sekolah | `mosque-overview.jpg` | `mosque-reference.jpg` | Q09 (Pemalsuan QR Donasi) |
| `canteen` | Kantin Sekolah | `canteen-overview.jpg` | *(tersedia)* | Q10 (Manipulasi QRIS Kantin) |
| `multipurpose` | Aula Serbaguna | `multipurpose-hall-overview.jpg`| `multipurpose-hall-reference.jpg`| Q11 (Rogue Wi-Fi Acara) |
| `sports_ground` | Lapangan Sekolah | `sports-ground-overview.jpg` | `sports-ground-reference.jpg` | Area Sosialisasi / Prolog |
| `campus_gate` | Gerbang Kampus | `campus-gate-overview.jpg` | `campus-gate-reference.jpg` | Pos Masuk Tim Investigasi |

*Catatan Aset Karakter:* Saat ini baru tersedia satu gambar karakter siswa (`static/images/student_andi.png`). Belum ada sprite sheet animasi, rigging 2D, maupun variasi ekspresi emosi.

---

## 3. WORLD DESIGN: EKOLOGI KAMPUS & RUANG VIRTUAL

Untuk menciptakan atmosfer investigasi yang imersif tanpa membebani kompleksitas render, dunia permainan CyberQuest AI dibagi menjadi dua lapis realitas:

```
+-----------------------------------------------------------------------------------+
|                        WORLD DESIGN ARCHITECTURE DUALITY                          |
+-----------------------------------------------------------------------------------+
|                                                                                   |
|  [ LAYER 1: DUNIA FISIK SEKOLAH ]                   [ LAYER 2: RUANG SIBER / VIRTUAL ] |
|  - Lapangan Olahraga (Pertemuan & Gosip)            - Simulator Gawai / Ponsel Siswa |
|  - Ruang Kelas (Insiden LMS Andi)                   - Webmail Sekolah & LMS Cloud |
|  - Laboratorium Komputer (Infeksi Jaringan)         - Terminal Konsultasi AI (TF-IDF)  |
|  - Kantin Sekolah (Stiker QRIS Palsu)               - Ruang Forensik BKT Detektif    |
|  - Ruang Admin / Kepala Sekolah                     - Log Akses Database Anggota     |
|                                                                                   |
|  Interaksi: NPC berbicara, cemas, gestur gawai      Interaksi: Zoom bukti, audit URL |
+-----------------------------------------------------------------------------------+
```

### Matriks Pemetaan Lokasi & Insiden:

| Lokasi | Fungsi Cerita | Karakter Utama | Potensi Serangan Phishing | Interaksi Pemain |
|---|---|---|---|---|
| **Lapangan Sekolah** | Titik awal krisis; tempat siswa berkumpul santai sebelum panik. | Andi & Riko (Teman Sekelas) | Pesan SMS/WA beasiswa berhadiah kuota belajar. | Berbicara dengan karakter, melihat layar HP yang disodorkan. |
| **Ruang Kelas X** | Tempat kejadian perkara akun LMS Andi dibajak. | Andi & Bu Ratna (Wali Kelas) | Email phishing domain tiruan (`.invalid`) meminta password. | Menganalisis header pesan, menenangkan Andi yang panik. |
| **Lab Komputer** | Pusat ancaman teknis; 5 PC terkunci peringatan malware. | Raka (Teknisi Lab) | Phishing unduhan software ujian bajakan / file payload. | Memeriksa riwayat download browser dan prompt sistem. |
| **Perpustakaan** | Suasana hening terganggu oleh anomali akun peminjaman buku. | Pak Budi (Pustakawan) | Spear-phishing kredensial staf katalog perpus. | Membandingkan URL form login resmi vs form penipuan. |
| **Ruang Administrasi** | Target bernilai tinggi; ancaman transfer dana BOS dan beasiswa. | Pak Danu (Staf Tata Usaha) | Business Email Compromise (BEC) berkedok dinas pendidikan. | Meneliti tanda tangan digital dan alamat email dinas. |
| **Kantin Sekolah** | Transaksi ramai jam istirahat; kerugian finansial siswa. | Mbok Siti (Kasir Kantin) | QR code phishing (Quishing) stiker barcode ditempel ulang. | Memindai stiker fisik QR, memeriksa string URL decode. |
| **Markas Detektif Siber** | Ruang virtual pemain untuk refleksi BKT dan konsultasi ML. | Sistem AI CyberQuest (Agent) | Sintesis pola ancaman dan pemodelan profil kompetensi. | Membaca dashboard BKT, berkonsultasi dengan model ML. |

---

## 4. MAIN STORYLINE: "THE PHANTOM PROTOCOL"

### Sinopsis Utama:
SMA Terpadu Pahoa sedang bersiap meluncurkan sistem digitalisasi kampus terpadu bernama **"EduConnect Campus Hub"**. Tiga hari menjelang peresmian, serangkaian insiden keamanan ganjil melanda seluruh penjuru sekolah. Mulai dari akun LMS siswa berprestasi yang tiba-tiba mengirim pesan spam, PC laboratorium yang terkunci pesan mencurigakan, hingga staf administrasi yang hampir mentransfer data sensitif beasiswa.

Pelaku—yang menamakan dirinya **"ShadowCurator"**—bukan peretas yang menjebol firewall dengan kode rumit, melainkan memanfaatkan titik terlemah keamanan: **rekayasa psikologis manusia (Social Engineering) dan pesan palsu (Phishing)**.

Pemain berperan sebagai **Ketua Unit Respon Cepat Siber Siswa (CyberQuest Squad)**. Bersama konsultan AI investigatif, pemain harus mendatangi setiap ruangan di sekolah, mewawancarai saksi yang tertekan, mengumpulkan remah bukti digital dari gawai mereka, meminta pertimbangan model deteksi AI, dan menentukan tindakan penyelamatan sebelum portal utama sekolah dibuka secara publik.

---

## 5. RANCANGAN MISI KASUS Q01–Q05

Setiap misi didesain dengan struktur naratif investigatif 12 langkah:

```
[ Latar Lokasi ] -> [ Dialog Pembuka ] -> [ Masalah & Emosi ] -> [ Gawai Disodorkan ] 
       -> [ Pemeriksaan Bukti E1-E5 ] -> [ Bimbingan Konsultasi AI ] 
       -> [ Pengambilan Keputusan Aman ] -> [ Resolusi & Konsekuensi ] -> [ Update Profil BKT ]
```

---

### KASUS Q01: "Akun Siswa Diretas"
* **Lokasi:** Ruang Kelas X (Sore hari, suasana kelas lengang setelah bel pulang).
* **Karakter:** Andi (Siswa berprestasi yang panik) & Bu Ratna (Wali kelas yang mendampingi).
* **Latar Kejadian:** Nilai tugas akhir Andi di LMS tiba-tiba terhapus dan profilnya berganti foto ejekan. Andi baru saja membuka pesan tautan darurat 30 menit yang lalu.
* **Dialog Pembuka:**
  > *Andi (napas terengah-engah, memegang ponsel dengan tangan gemetar):*  
  > "Kak! Tolongin aku! Semua berkas portofolio lombaku di LMS hilang! Tadi ada pesan mengatasnamakan admin pusat, katanya akunku kena login ilegal dan bakal dihapus permanen kalau nggak verifikasi password sekarang..."
* **Masalah yang Ditemukan:** Andi mendapat email peringatan kedaluwarsa akun dengan batas waktu 30 menit dari alamat `no-reply@lms-akun-bantuan.invalid`.
* **Bukti Digital yang Diperiksa:**
  * **E1 (Sender):** Alamat domain pengirim `lms-akun-bantuan.invalid` bukan domain sekolah `.sch.id`.
  * **E2 (Sensitive Data):** Formulir meminta kata sandi lama dan kata sandi baru secara terbuka.
  * **E3 (URL):** Tautan tombol verifikasi mengarah ke protokol HTTP biasa dan domain freehost.
  * **E5 (Social Eng):** Tekanan psikologis urgensi ekstrem: *"Akun dihapus permanen dalam 30 menit!"*
* **Interaksi Pemain:** Pemain menenangkan Andi, meminta gawai ponselnya, melakukan inspeksi header pesan, dan memasukkan teks pesan ke konsultasi model Machine Learning.
* **Pilihan Keputusan:**
  * **Opsi A (Aman):** Jangan masukkan password. Ambil tangkapan layar bukti, segera lapor ke admin server sekolah untuk memutus sesi login liar.
  * **Opsi B (Berisiko):** Coba klik tautan pemulihan untuk melihat apakah tugas bisa kembali.
  * **Opsi C (Pasif):** Hapus email tersebut dan buat akun LMS baru dari nol.
* **Konsekuensi Opsi A:** Akun Andi berhasil dibekukan oleh admin TI sebelum peretas mengunduh data pribadi lainnya; portofolio berhasil dipulihkan dari cadangan server kemarin malam.
* **Dialog Penutup:**
  > *Andi (menghela napas lega):*  
  > "Untung Kakak periksa domainnya tadi! Aku hampir aja panik dan ketik ulang passwordku di web palsu itu. Terima kasih banyak, Kak!"
* **Hubungan Cerita:** Admin server menemukan bahwa pelaku mengirimkan email serupa ke teknisi lab komputer untuk mencari akses level jaringan yang lebih tinggi $\rightarrow$ Membuka petunjuk ke **Q02**.

---

### KASUS Q02: "Serangan Malware di Lab Komputer"
* **Lokasi:** Laboratorium Komputer 1 (Lampu ruangan temaram, suara dengung kipas server terdengar gelisah).
* **Karakter:** Raka (Teknisi Lab Komputer muda, tampak stres di depan deretan layar PC).
* **Latar Kejadian:** Lima komputer praktikum terkunci dengan tampilan layar hitam bertuliskan dokumen telah terenkripsi dan meminta transfer tebusan.
* **Dialog Pembuka:**
  > *Raka (mengacak-acak rambutnya, menunjuk salah satu layar PC):*  
  > "Kacau... benar-benar kacau! Besok ada gladi bersih simulasi ujian online. Tadi saya terima email yang katanya pembaruan sertifikat sistem ujian dari `support@restore-files.invalid`. Begitu filenya diekstrak, layarnya langsung berubah merah begini..."
* **Masalah yang Ditemukan:** Phishing berkedok instalasi patch keamanan resmi yang membawa muatan ransomware.
* **Bukti Digital:** Ekstensi file berkedok `.pdf.exe`, domain pemulihan tidak sah, teks ancaman penghapusan kunci dekripsi dalam hitungan jam.
* **Interaksi Pemain:** Memeriksa kabel jaringan LAN, memeriksa riwayat unduhan, dan menganalisis pesan tebusan menggunakan AI Consultation.
* **Pilihan Keputusan:**
  * **Opsi A (Aman):** Cabut segera seluruh kabel LAN lab komputer untuk isolasi jaringan. Jangan pernah membayar tebusan, bersihkan sistem menggunakan backup instalasi master offline.
  * **Opsi B (Bahaya):** Hubungi nomor kontak telegram pelaku tebusan untuk meminta keringanan biaya.
  * **Opsi C (Keliru):** Restart paksa seluruh komputer dan colokkan flashdisk cadangan untuk menyalin data.
* **Konsekuensi Opsi A:** Isolasi jaringan berhasil mencegah ransomware menyebar ke server database perpustakaan dan ruang kepala sekolah; glade bersih dapat diselamatkan dengan citra master cadangan.
* **Dialog Penutup:**
  > *Raka (menepuk pundak pemain):*  
  > "Langkah cepatmu mencabut kabel jaringan menyelamatkan seluruh server sekolah, Bung! Kalau tadi sempat merembet ke ruang administrasi, tamat riwayat kita."
* **Hubungan Cerita:** Raka melihat log lalu lintas data mengarah pada upaya pembobolan data penelitian di Lab IPA $\rightarrow$ Membuka kasus bonus **Q03**.

---

### KASUS Q03 (Bonus Case): "Data Penelitian Bocor"
* **Lokasi:** Laboratorium IPA Terpadu (Aroma bahan kimia ringan, mikroskop berjejer rapi).
* **Karakter:** Nadia (Asisten Praktikum Siswa Kelas XI).
* **Latar Kejadian:** Laporan penelitian kompetisi sains nasional tiba-tiba beredar di grup publik. Padahal Nadia hanya bermaksud membagikan link ke guru pembimbing.
* **Catatan Edukatif BKT:** Kasus ini merupakan kasus investigasi audit konfigurasi akses awan (*cloud permissions*), sehingga **tidak menghasilkan observasi BKT** (sesuai kontrak Tahap 1–2).
* **Dialog Pembuka:**
  > *Nadia (menatap layar tablet dengan mata berkaca-kaca):*  
  > "Kak, riset tim kami buat lomba karya ilmiah bocor. Padahal saya cuma kirim link folder Google Drive ke Pak Guru. Kok log-nya mencatat ada 40 pengunjung asing yang mengunduh drafnya?"
* **Interaksi & Resolusi:** Pemain memeriksa izin berbagi berkas (*Anyone with the link can edit/view* vs *Restricted to domain*). Pemain mengubah izin ke mode privat terverifikasi dan mencabut tautan publik.

---

### KASUS Q04: "Pencurian Data Anggota Perpustakaan"
* **Lokasi:** Ruang Perpustakaan (Deretan rak buku kayu tinggi, suasana tenang).
* **Karakter:** Pak Budi (Pustakawan senior berkacamata tebal).
* **Latar Kejadian:** Pak Budi menerima email yang meminta validasi kata sandi master akun pustakawan karena server katalog sedang "migrasi darurat".
* **Dialog Pembuka:**
  > *Pak Budi (berbisik agar tidak mengganggu pengunjung):*  
  > "Nak, bapak bingung. Tadi ada email dari 'Tim Katalog Pusat'. Mereka bilang kalau bapak tidak mengonfirmasi password admin perpustakaan sebelum jam 5 sore, seluruh kartu anggota siswa akan dinonaktifkan."
* **Bukti Digital:**
  * **E1 (Sender):** Pengirim menggunakan alamat palsu `security@library-secure.invalid`.
  * **E3 (URL):** Tautan form validasi mengarah ke web phishing penampung kredensial.
  * **E5 (Social Eng):** Menakut-nakuti bahwa siswa tidak akan bisa meminjam buku pelajaran esok hari.
* **Resolusi:** Pemain membimbing Pak Budi menolak form tersebut dan memeriksa status server perpustakaan melalui telepon internal langsung ke ruang staf TI.

---

### KASUS Q05: "Penipuan Beasiswa Digital"
* **Lokasi:** Ruang Administrasi & Keuangan (Meja penuh berkas resmi stempel sekolah).
* **Karakter:** Pak Danu (Staf Administrasi Sekolah).
* **Latar Kejadian:** Email masuk dengan kop surat lambang kementerian pendidikan mengumumkan bantuan dana beasiswa digital Rp 5.000.000 per siswa, namun mewajibkan sekolah mengunggah daftar username, password, dan nomor induk kependudukan siswa penerima.
* **Dialog Pembuka:**
  > *Pak Danu (memegang berkas print-out email dengan antusias):*  
  > "Wah, tim detektif kebetulan sekali lewat! Lihat ini, sekolah kita terpilih program hibah beasiswa digital kementerian! Tapi syaratnya bapak harus unggah data login LMS dan NIK seluruh siswa kelas X dalam waktu 2 jam. Bapak sedang mau kirim nih!"
* **Bukti Digital:** Manipulasi otoritas instansi tinggi, lampiran format form rahasia, desakan tenggat waktu 2 jam, domain pengirim publik tiruan bukan `.kemdikbud.go.id`.
* **Resolusi:** Pemain menunjukkan bukti kejanggalan domain dan menjelaskan risiko identitas siswa diperjualbelikan; Pak Danu membatalkan pengiriman data dan menghubungi kontak narahubung resmi kementerian untuk verifikasi.

---

## 6. DAFTAR KARAKTER & DESAIN VISUAL

```
+-----------------------------------------------------------------------------------+
|                        CYBERQUEST AI CHARACTER ROSTER                             |
+-----------------------------------------------------------------------------------+
| 1. PEMAIN (Detektif Siber) : Avatar representatif murid berseragam rompi detektif.|
| 2. ANDI (Siswa Korban Q01) : Cerdas, energik, ekspresi panik saat HP dipegang.    |
| 3. RAKA (Teknisi Lab Q02)  : Kemeja lab santai, kacamata, gestur mengusap kepala.|
| 4. NADIA (Siswa Lab Q03)   : Rapih, membawa map berkas praktikum, ekspresi cemas. |
| 5. PAK BUDI (Perpus Q04)   : Pustakawan paruh baya, ramah, bingung melihat layar.|
| 6. PAK DANU (Admin Q05)    : Staf formal, berkemeja batik, awalnya sangat yakin.  |
| 7. AGENT "SENTINEL" (AI)   : Visual asisten hologram cybernetik yang suportif.    |
+-----------------------------------------------------------------------------------+
```

### Detail Spesifikasi Aset Karakter:
* **Format:** 2D Vector Sprites dengan resolusi tinggi (PNG transparan) atau SVG layering.
* **Dimensi Efektif:** $600 \times 800\text{ px}$ (proporsional setengah badan / torso-up pada dialog view).
* **State Ekspresi Wajah yang Diperlukan:**
  1. `idle_neutral`: Ekspresi standar tenang.
  2. `talking`: Mulut bergerak 3-frame sinkron dengan kemunculan teks dialog.
  3. `worried_shocked`: Alis berkerut, mata melebar (digunakan saat memaparkan insiden).
  4. `relieved_happy`: Tersenyum lega setelah kasus ditangani dengan aman.
* **State Gestur Tangan / Tubuh:**
  1. `holding_phone`: Menjulurkan tangan memegang gawai ponsel ke arah layar pemain.
  2. `pointing_screen`: Menunjuk laptop atau monitor PC.
  3. `scratch_head`: Gestur bingung/stres.

---

## 7. DIALOG DESAIN NATURAL & INTERAKTIF

Dialog dirancang dengan kaidah **Show, Don't Tell** (menghindari kesan membaca modul materi pelajaran).

### Contoh Siklus Percakapan Interaktif (Kasus Q01):

```mermaid
sequenceDiagram
    autonumber
    actor Andi as Andi (Siswa Kelas X)
    actor Player as Pemain (Detektif Siber)
    actor AI as Sentinel (AI Consultant)
    
    Andi->>Player: "Kak, tolongin aku! Katanya akunku diretas dan tugas lombaku bakal dihapus!"
    Note over Andi: [Animasi: Karakter gelisah, menyodorkan smartphone ke depan]
    
    Player->>Andi: Opsi 1: "Tarik napas dulu, Andi. Kapan pesan itu masuk dan apa isinya?"
    Player->>Andi: Opsi 2: "Coba sini lihat HP-mu, jangan sentuh tautan apa pun dulu."
    
    Andi->>Player: "Ini layarnya, Kak. Ada peringatan merah 30 menit dari 'Pusat Bantuan LMS'..."
    Note over Player: [Transisi Layar: Kamera zoom-in ke layar ponsel Andi]
    
    Player->>Player: Memilih bukti: E1 (Domain Pengirim) & E5 (Urgensi 30 Menit)
    Player->>AI: Klik "Konsultasikan dengan AI"
    AI-->>Player: "Model mendeteksi pola urgensi buatan dan domain tidak terdaftar di DNS sekolah."
    
    Player->>Andi: "Tenang, Andi. Ini web tiruan. Passwordmu aman selama kamu nggak isi form itu."
    Note over Andi: [Animasi: Bahu turun rileks, ekspresi wajah tersenyum lega]
```

---

## 8. STORYBOARD ANIMASI ADEGAN MISI

Berikut adalah alur storyboard 4-adegan untuk implementasi frontend:

| Scene | Lokasi & Latar | Karakter & Aset | Gerakan & Animasi | Teks / Dialog | Transisi Kamera |
|---|---|---|---|---|---|
| **Scene 1: The Alert** | Ruang Kelas X (Sore) | Andi (Torso-up) | Karakter melangkah masuk dari kiri layar; gestur tangan gemetar memegang ponsel; ekspresi *worried*. | *"Kak, tolongin aku! Akun kelasku dibajak!"* | Fade-in lembut panel latar belakang kelas. |
| **Scene 2: Phone Presentation** | Ruang Kelas X | Andi & Smartphone Prop | Karakter Andi mengulurkan tangan; objek ponsel bergerak membesar (*zoom-in*) ke bagian tengah kanan layar. | *"Tadi ada email yang bilang nilaiku bakal dihapus dalam 30 menit..."* | Kamera mempersempit fokus (*blurring background* kelas). |
| **Scene 3: Investigation Lens** | Layar Ponsel Andi (Simulator) | Antarmuka Email Gawai | Tampilan email interaktif; kursor pemain berubah menjadi kaca pembesar forensik; efek highlight cyan saat bukti diklik. | *(Teks email dari Edukasi LMS)* | Zoom transisi ke tablet investigasi. |
| **Scene 4: The Safe Decision** | Ruang Kelas X | Andi & Pemain | Pemain memilih tindakan "Periksa log & jangan bagi password"; Andi mengangguk mantap; ikon perisai hijau menyala. | *"Syukurlah! Bukti sudah disimpan, admin sedang reset sesi."* | Efek glow perisai $\rightarrow$ Fade ke halaman Quest Result. |

---

## 9. RANCANGAN & REDESAIN HALAMAN GAME

Alih-alih membuat 13 halaman HTML terpisah yang membebani routing Flask, arsitektur antarmuka dirampingkan menjadi **4 Pilar Halaman Utama yang Saling Terintegrasi Secara Mulus**:

```
[ 1. PORTAL UTAMA / DASHBOARD ] 
          │  (Klik "Mulai Misi" / Rekomendasi Adaptif)
          ▼
[ 2. PETA KAMPUS TAKTIS 2.5D (SCHOOL MAP) ]
          │  (Klik Marker Kasus / Ruangan)
          ▼
[ 3. STAGE INVESTIGASI TERPADU (INSPECTION SCENE) ]
    ├─ Lapisan A: Adegan Visual & Percakapan Saksi (Animated Scene)
    ├─ Lapisan B: Simulator Artefak / Gawai Interaktif (Artifact View)
    └─ Lapisan C: Panel Forensik Bukti & Keputusan AI (Decision Deck)
          │  (Kirim Keputusan Aman)
          ▼
[ 4. LAPORAN HASIL DEBRIEFING (QUEST RESULT) ]
```

### Detail Komponen Halaman:

#### Halaman 1: Cyber Command Portal (`templates/dashboard.html`)
* **Header:** Status siaga siber kampus, profil pemain, skor total detektif.
* **Pilar BKT Telemetri:** 4 kartu status kompetensi (*Sender, URL, Social Eng, Safe Decision*) dengan status kecukupan data.
* **Hero Directive:** Kartu kasus adaptif rekomendasi AI yang langsung mengarahkan pemain ke lokasi kasus terlemah.

#### Halaman 2: Peta Taktis Kampus (`templates/school_map.html`)
* **Tampilan:** Perspektif isometrik 2.5D fotorealistis.
* **Interaktivitas:** Pin kasus berdenyut (*pulse animation*); hover pada gedung menampilkan nama saksi dan status ancaman; klik pada gedung memicu transisi masuk ke ruangan.

#### Halaman 3: Stage Investigasi Terpadu (`templates/investigation.html` - *Redesign*)
* **Bagian Kiri (The Encounter):** Stage visual saksi. Menampilkan latar ruangan nyata (`classroom-reference.jpg`), karakter dengan animasi pernapasan CSS (*breathing effect*), balon dialog komik modern, serta pilihan kalimat tanya investigatif.
* **Bagian Kanan (The Device Inspection):** Tampilan gawai ponsel/tablet yang realistis. Pemain dapat menyorot header email, memeriksa tautan URL asli, dan menandai bukti (E1–E5).
* **Bagian Bawah (The Tactical Console):** Konsultasi Machine Learning real-time (TF-IDF), tombol keputusan tindakan (A, B, C), dan kolom argumen logis.

#### Halaman 4: Debriefing & Akuntabilitas (`templates/quest_result.html`)
* Rekapitulasi skor, umpan balik konsekuensi nyata terhadap sekolah, visualisasi perubahan mastery BKT, dan tombol navigasi langsung ke kasus berikutnya.

---

## 10. REKOMENDASI TEKNOLOGI ANIMASI

Setelah mengaudit dependensi proyek (tanpa mengizinkan framework berat seperti Three.js atau engine game pihak ketiga yang membebani browser siswa), berikut perbandingan teknologi animasi yang paling realistis:

| Teknologi | Kelebihan | Kelemahan | Rekomendasi untuk Proyek Ini |
|---|---|---|---|
| **A. CSS Keyframe + Sprite Sheet** | Bobot sangat ringan (<50 KB), native di seluruh browser, zero-dependency, performa 60 FPS stabil di laptop kentang. | Butuh pemotongan frame sprite animasi karakter yang rapi. | ⭐ **Sangat Direkomendasikan (Pilar Utama)** |
| **B. Lottie (bodymovin / JSON)** | Grafis vektor tajam di semua resolusi, animasi halus dari Adobe After Effects / Figma. | Membutuhkan library JS tambahan (`lottie-web`), file JSON perlu dibuat via software desain. | 💡 **Opsional untuk Ikon/Gimmick UI** |
| **C. Spine 2D / Canvas Engine** | Rigging tulang fleksibel, variasi animasi dinamis. | Kompleksitas kode tinggi, butuh lisensi runtime dan engine rendering tambahan. | ❌ **Terlalu Kompleks untuk UAS** |
| **D. SVG Native Layering** | Skalabilitas ukuran sempurna, warna bisa diubah via CSS variables. | Terbatas untuk pergerakan organ tubuh yang rumit. | 💡 **Bagus untuk Balon Dialog & Efek HUD** |

### Keputusan Pendekatan Animasi:
Gunakan **Pendekatan Hybrid: CSS Keyframes + Layered Sprite States**.  
Karakter dipecah menjadi layer badan, layer ekspresi wajah, dan layer gawai. Animasi pernapasan (*idle breathing*), kedipan mata (*eye-blink*), dan anggukan kepala dijalankan murni menggunakan CSS hardware-accelerated (`transform: translateY()` dan `opacity`), sehingga sangat hemat sumber daya pada pengujian LAN multi-perangkat.

---

## 11. KEBUTUHAN ASET VISUAL & AUDIO

```
+-----------------------------------------------------------------------------------+
|                           VISUAL & AUDIO ASSET PACK                               |
+-----------------------------------------------------------------------------------+
| 1. BACKGROUNDS (12 Area Kampus)  : Tersedia 100% di static/images/rooms/          |
| 2. CHARACTER PROPS               : Gawai Smartphone, Tablet, Badge Detektif      |
| 3. CHARACTER SPRITES             : Andi, Raka, Nadia, Pak Budi, Pak Danu          |
| 4. HUD / UI CYBERNETIC ICONS     : Magnifier, Shield, Bug, Warning Radar, Lock    |
| 5. AUDIO CUES (Web Audio API)    : Beep gawai, Pesan masuk, Suara buzzer aman     |
+-----------------------------------------------------------------------------------+
```

---

## 12. INTEGRASI DENGAN MACHINE LEARNING (BKT & TF-IDF)

Peningkatan visual dan cerita **sama sekali tidak mengubah kontrak backend**. Seluruh interaksi naratif bermuara pada endpoint yang telah teruji:

```
[ Dialog Saksi ] 
       │ 
       ▼
[ Pemilihan Bukti Digital (E1-E5) ] 
       │ 
       ├─► POST /api/investigation/analyze ──► [ Model TF-IDF + Logistic Regression ]
       │                                       (Mengembalikan skor risiko & saran sinyal)
       ▼
[ Keputusan Tindakan (Action A/B/C) ] 
       │ 
       ▼
  POST /api/submit-decision
       │
       ├─► Game Engine: Hitung Skor Kasus (Rubrik)
       ├─► Player Intelligence: Atomic Replay Protection (SQLite)
       ├─► BKT Service: Update P(L) 4 Kompetensi
       └─► Return JSON: { redirect: "/quest-result", bkt_updated: true }
```

Kontrak data 4 kompetensi (`sender_verification`, `url_verification`, `social_engineering`, `safe_decision`) tetap terjaga 100% konsisten.

---

## 13. PRIORITAS IMPLEMENTASI BERDASARKAN TINGKAT KEPENTINGAN

```
URUTAN PRIORITAS PENGEMBANGAN:

[ TINGKAT 1: CRITICAL CORE ]
  - Pembuatan Layer Panggung Dialog Karakter di templates/investigation.html.
  - Integrasi visual background ruangan riil (classroom, lab, library) sesuai data kasus.
  - Implementasi animasi CSS Idle & Gestur gawai pada karakter.

[ TINGKAT 2: NARRATIVE IMMERSION ]
  - Perluasan skrip dialog natural interaktif untuk kasus Q01–Q05.
  - Transisi visual zoom-in dari pertemuan karakter menuju simulator gawai.
  - Perbaikan komponen UI tablet gawai agar terasa seperti smartphone modern.

[ TINGKAT 3: FEEDBACK & POLISHING ]
  - Animasi reaksi karakter pada halaman Quest Result (Lega vs Cemas).
  - Efek suara audio synthesizer Web Audio API saat menemukan bukti ganjil.
  - Polishing responsif di layar tablet dan laptop siswa.
```

---

## 14. ESTIMASI KOMPLEKSITAS & REKOMENDASI LANGKAH SELANJUTNYA

* **Total Estimasi Beban Rekayasa:** Sedang (*Medium*).
* **Faktor Kemudahan:** Seluruh logika backend, database SQLite, BKT, machine learning, dan aset foto ruangan **sudah 100% tersedia dan stabil di branch `adaptive-ml`**. Tidak ada perubahan skema database yang diperlukan.
* **Fokus Pekerjaan:** Transformasi lapisan presentasi frontend (`investigation.html` dan `main.css`).

### Rekomendasi Urutan Eksekusi Bertahap (Setelah Blueprint Ini Disetujui):
1. **Langkah 1 (Mock & Layout):** Buat prototipe panggung visual karakter pada kasus percontohan `Q01` di `templates/investigation.html` menggunakan CSS animasi murni.
2. **Langkah 2 (Ekspresi & Dialog):** Integrasikan variasi ekspresi karakter dan pohon dialog interaktif sederhana untuk Q01–Q05.
3. **Langkah 3 (Verifikasi Regresi):** Jalankan kembali test suite 70 tes untuk memastikan tidak ada kontrak API investigasi yang terganggu.

---
*Blueprint ini disusun secara komprehensif sebagai acuan teknis dan desain naratif sebelum pekerjaan kode dimulai.*

