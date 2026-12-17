# Panduan Instalasi & Eksekusi Lokal — CyberQuest AI
### Sistem Pertahanan Siber Sekolah Berbasis Gamifikasi Forensik & Machine Learning NLP

---

## 1. Deskripsi Proyek

**CyberQuest AI** adalah platform pembelajaran edukasi forensik keamanan siber berbasis web yang dirancang khusus untuk lingkungan sekolah menengah dan perguruan tinggi. Aplikasi ini memadukan konsep *Serious Game* investigasi insiden siber dengan kecerdasan buatan (*Machine Learning*) yang dibangun murni secara mandiri menggunakan library **Scikit-Learn Python**.

### Karakteristik Utama Arsitektur:
1. **100% In-House Machine Learning:** Model klasifikasi teks ancaman, detektor URL mencurigakan, dan evaluator nalar siswa (*Automated Short Answer Grading - ASAG*) dilatih dan dijalankan murni di CPU lokal tanpa memanggil API pihak ketiga (seperti OpenAI, Gemini, atau Claude).
2. **Explainable AI (XAI):** Model tidak hanya menghasilkan persentase risiko (*risk gauge*), tetapi mengekstraksi bobot koefisien fitur kata kunci leksikal pemicu ancaman (*phishing signals*) dan kata kunci sah (*legitimate signals*).
3. **Multi-Mode Gameplay:**
   - **Mode Solo (Mandiri):** Menyelidiki 11 skenario forensik di peta kampus interaktif.
   - **Mode Multiplayer (Kompetisi):** Fasilitator dapat membuat ruang tanding (*room*) dengan kapasitas kustom (50, 100, 150 peserta) dengan sinkronisasi skor dan live leaderboard otomatis.
   - **Terminal Riset AI Lab:** Sandbox interaktif untuk menguji sensitivitas model ML secara bebas menggunakan preset forensik.
   - **Instrumen Evaluasi PkM:** Pre-Test, Post-Test, dan Kuesioner Evaluasi Skala Likert berstandar Pengabdian kepada Masyarakat (PkM) dengan ekspor data CSV.

---

## 2. Kebutuhan Sistem (System Requirements)

* **Sistem Operasi:** Windows 10/11, macOS, atau Linux (Ubuntu/Debian).
* **Python:** Versi 3.10, 3.11, atau 3.12.
* **Peramban Web:** Google Chrome, Microsoft Edge, atau Mozilla Firefox versi terbaru.
* **Koneksi Jaringan:** Tidak memerlukan koneksi internet aktif saat dijalankan (seluruh dependensi dan model tersimpan lokal).

---

## 3. Langkah Instalasi Mandiri (Setup Guide)

Buka terminal (Command Prompt / PowerShell di Windows, atau Terminal di macOS/Linux), lalu ikuti 3 langkah berikut:

### Langkah 1: Masuk ke Folder Proyek
```bash
cd CyberQuest-AI
```

### Langkah 2: Buat & Aktifkan Lingkungan Virtual (Virtual Environment)
* **Pada Windows (PowerShell):**
  ```powershell
  python -m venv venv
  .\venv\Scripts\Activate.ps1
  ```
  *(Jika muncul restriksi eksekusi skrip di PowerShell, jalankan: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` terlebih dahulu)*.

* **Pada Windows (Command Prompt):**
  ```cmd
  python -m venv venv
  venv\Scripts\activate.bat
  ```

* **Pada macOS / Linux:**
  ```bash
  python3 -m venv venv
  source venv/bin/activate
  ```

### Langkah 3: Pasang Dependensi Resmi
```bash
pip install -r requirements.txt
```

---

## 4. Cara Menjalankan Server Lokal

Terdapat dua mode untuk menjalankan aplikasi secara lokal:

### Opsi A: Mode Standar (Development Server)
Sangat cocok untuk pengujian cepat dan demonstrasi fungsional:
```bash
python app.py
```
Aplikasi akan berjalan di: **`http://127.0.0.1:5000`**

### Opsi B: Mode Produksi Multi-Threaded (Waitress WSGI)
Direkomendasikan saat menguji simulasi ruang multiplayer dengan banyak peserta di jaringan LAN/Wi-Fi:
```bash
python run_production.py
```
Aplikasi akan berjalan pada seluruh antarmuka jaringan (`0.0.0.0:5000`), sehingga dapat diakses oleh perangkat lain di jaringan Wi-Fi yang sama melalui IP lokal komputer Anda (misal: `http://192.168.x.x:5000`).

---

## 5. Panduan Pengujian Fitur untuk Penguji / Dosen

Setelah server berjalan, buka peramban web dan jelajahi rute-rute utama berikut:

| Rute URL | Nama Fitur | Deskripsi untuk Pengujian |
| :--- | :--- | :--- |
| **`/`** | **Dashboard Komando** | Antarmuka beranda 1-layar responsif dengan 3 akses cepat: *Main Sendiri*, *Multiplayer Room*, dan *Pre-Test*. |
| **`/school-map`** | **Peta Misi Kampus** | Peta isometrik 5 zona sekolah (Gerbang, Lab Komputer, Perpustakaan, Lapangan, Ruang Guru) dengan penanda kasus aktif. |
| **`/investigation/Q01`** | **Ruang Forensik Kasus** | Simulasi analisis artefak email, pemeriksaan tautan, dialog saksi digital, dan pengumpulan bukti. |
| **`/ai-lab`** | **Terminal Riset AI** | Sandbox eksplorasi model Machine Learning. Masukkan teks bebas atau pilih 4 preset skenario untuk melihat kalkulasi *Risk Gauge*, bobot *TF-IDF N-Gram*, dan penjelasan *Explainable AI (XAI)* secara real-time. |
| **`/multiplayer`** | **Arena Multiplayer** | Panel pembuatan room lomba. Tentukan nama room dan kapasitas (50, 100, 150 peserta). Sistem akan menghasilkan kode room unik (misal: `CQ-1234`) dan link langsung untuk peserta. |
| **`/room/<kode_room>`** | **Live Leaderboard Room** | Papan peringkat kompetisi real-time dengan pembaruan otomatis setiap 5 detik. |
| **`/facilitator`** | **Panel Fasilitator / Dosen** | Dashboard pemantauan statistik penguasaan materi (*Bayesian Knowledge Tracing*), rekapitulasi nilai, dan unduh data evaluasi CSV. <br>**Passkey Masuk:** `admin123` |
| **`/pre-test`** | **Instrumen Pre-Test** | Soal diagnostik literasi keamanan siber (5 butir pilihan ganda). |

---

## 6. Verifikasi Pengujian Otomatis (Software Quality Assurance)

Proyek ini telah dilengkapi dengan rangkaian pengujian unit (*Unit Testing*) komprehensif menggunakan **PyTest** untuk memverifikasi keabsahan logika bisnis, akurasi Machine Learning, evaluasi nalar NLP, dan integritas database:

```bash
pytest tests/test_ml_and_routes.py tests/test_ai_lab.py tests/test_reasoning_evaluator.py tests/test_hybrid_scoring_s02.py tests/test_leaderboard_multiplayer.py -v
```

Hasil pengujian mencakup 31 skenario uji otomatis dengan status **100% Passed**.

---

## 7. Melatih Ulang Model Machine Learning (Opsional)

Jika ingin memverifikasi proses pelatihan model Scikit-Learn dari nol:
```bash
python -m src.ml.train
```
Skrip akan membaca korpus data latih terpadu (1.734 sampel) di `data/processed/phishing_corpus_expanded.csv`, mengeksekusi *5-Fold Stratified Cross-Validation*, menampilkan Confusion Matrix serta Classification Report, dan menyimpan artefak model terkalibrasi ke `models/phishing_pipeline.joblib`.

---
*Dikembangkan dengan dedikasi untuk edukasi keamanan siber Indonesia.*

