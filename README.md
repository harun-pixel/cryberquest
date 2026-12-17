# 🛡️ CyberQuest AI

**Aplikasi Game Edukasi Deteksi Phishing dan Rekayasa Sosial Berbasis Machine Learning**  
*Capstone Project UAS Keamanan Data (DSF01) & Pengabdian kepada Masyarakat (PkM)*

---

## 🌟 Tentang Aplikasi
**CyberQuest AI** adalah game edukasi keamanan digital (*serious game*) interaktif di mana pemain berperan sebagai **Tim Keamanan Digital Sekolah**. Pemain bertugas menyelidiki berbagai laporan insiden siber yang terjadi di lingkungan sekolah (Lab Komputer, Ruang Guru, Perpustakaan, Ruang Kepala Sekolah, dan Lapangan).

Siswa belajar mengenali tanda bahaya (*red flags*), menandai bukti kejanggalan, berkonsultasi dengan asisten Machine Learning (*risk gauge*), mengambil keputusan mitigasi yang aman, serta mengamati konsekuensi dari setiap keputusan yang diambil.

---

## 🚀 Fitur Unggulan
1. **Interactive School Map (`/school-map`):** Pemantauan area sekolah lengkap dengan indikator insiden aktif `[ ! ]`, status penyelesaian misi, dan HUD skor `0/50`.
2. **Ruang Investigasi Terpisah (`/investigation/<id>`):**
   - Dialog karakter pelapor (siswa/guru/staf) dengan ekspresi kontekstual.
   - Simulator email & chat dengan penyorotan pengirim dan URL mencurigakan.
   - Sistem penandaan bukti (*Selected Evidence Tags*) yang mengunci tombol AI sebelum pemain menganalisis bukti awal.
3. **Machine Learning Assistance & XAI:**
   - Model klasifikasi teks terlatih (`TF-IDF + Logistic Regression`) tersimpan dalam `models/phishing_pipeline.joblib`.
   - Speedometer gauge persentase risiko keamanan dan sinyal kata kunci yang memicu kecurigaan AI (*explainable AI*).
   - Edukasi keterbatasan AI: *"AI is a helper tool, not the automatic answer key"*.
4. **Keputusan Bercabang (*Branching Scenario*):** Kasus tertentu (misal pencurian OTP via WhatsApp) memiliki 2 keputusan berurutan yang mengubah alur cerita.
5. **Koleksi 10 Kasus Terverifikasi:** Kombinasi seimbang antara pesan phishing berbahaya dan komunikasi resmi sekolah yang sah (*legitimate*).
6. **Layar Evaluasi & Refleksi (`/quest-result`):** Bintang rating, gelar detektif (*Cyber Guardian*), catatan kesalahan (*Mistakes to Learn*), dan rangkuman aturan keamanan (*Key Cybersecurity Rules*).
7. **Modul Lengkap PkM Siswa (`/pre-test`, `/post-test`, `/feedback`):**
   - Instrumen Pre-Test & Post-Test 5 soal untuk mengukur *delta* peningkatan literasi siswa.
   - Formulir Feedback resmi 4 aspek (*Edukatif, Objektif, Akuntabel, Transparan* skala Likert 1-4) dan saran topik.
   - Panel Fasilitator PkM (`/facilitator`) dilengkapi fitur **Unduh Rekap CSV Otomatis** untuk lampiran laporan UAS.

---

## 🛠️ Arsitektur Teknologi
* **Backend:** Python 3.10+ / Flask 3.1
* **Machine Learning:** Scikit-Learn (`TfidfVectorizer`, `LogisticRegression`, `Pipeline`), Joblib
* **Data Processing:** Pandas, NumPy
* **Frontend:** HTML5 semantik, CSS3 modern (cyberpunk security dark theme, CSS Grid & Flexbox), Vanilla JavaScript (AJAX fetch API)
* **Testing:** Pytest / Unittest

---

## 📂 Struktur Repositori
```
CyberQuest-AI/
├── app.py                     # Entry point server Flask & REST endpoints
├── requirements.txt           # Dependensi pustaka Python
├── README.md                  # Dokumentasi proyek
├── data/
│   ├── raw/
│   │   └── phishing_dataset.csv # Dataset latih & uji
│   ├── cases/
│   │   └── missions.json        # Koleksi 10 skenario kasus & rubrik
│   └── evaluations/
│       └── records.json         # Penyimpanan hasil pre/post-test & feedback
├── models/
│   └── phishing_pipeline.joblib # Model ML scikit-learn terlatih
├── notebooks/
│   └── train_and_evaluate.ipynb # Notebook pelatihan & metrik evaluasi
├── src/
│   ├── game/
│   │   ├── engine.py          # Logika skor 0-50, rubrik & status misi
│   │   └── evaluation.py      # Kuis evaluasi pre/post test & rekap CSV
│   └── ml/
│       ├── train.py           # Script pelatihan model
│       └── predictor.py       # Service inferensi ML & explainability cues
├── static/
│   └── css/
│       └── main.css           # Styling responsif antarmuka
├── templates/
│   ├── dashboard.html         # Halaman beranda
│   ├── pre_test.html          # Halaman tes awal literasi siber
│   ├── school_map.html        # Peta pemantauan fasilitas sekolah
│   ├── investigation.html     # Ruang investigasi kasus & asisten AI
│   ├── quest_result.html      # Layar hasil evaluasi skor & debrief
│   ├── post_test.html         # Halaman tes akhir & pengukuran delta
│   ├── feedback.html          # Formulir umpan balik resmi Likert 1-4
│   └── facilitator.html       # Panel monitoring & export data PkM
├── tests/
│   ├── test_game_engine.py    # Pengujian logika permainan & rubrik
│   └── test_ml_and_routes.py  # Pengujian model ML & rute endpoint
└── docs/
    ├── project_scope.md       # Lingkup proyek & batasan keamanan
    ├── game_design.md         # Game Design Document (GDD)
    ├── model_card.md          # Spesifikasi & keterbatasan model ML
    ├── dataset_source.md      # Dokumentasi sumber dataset
    ├── integration_contract.md# Panduan integrasi tim
    ├── proposal_kegiatan_pkm.md# Proposal PkM sekolah mitra
    ├── modul_pelatihan_pkm.md # Modul materi untuk guru & siswa
    └── evaluasi_pre_post_test.md # Soal pre-test, post-test & feedback
```

---

## 💻 Panduan Menjalankan Aplikasi

### 1. Prasyarat
Pastikan Python 3.10 atau versi lebih baru telah terpasang di komputer Anda.

### 2. Kloning & Masuk ke Folder Proyek
```bash
git clone https://github.com/your-username/CyberQuest-AI.git
cd CyberQuest-AI
```

### 3. Buat dan Aktifkan Virtual Environment
* **Windows (PowerShell):**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  ```
* **macOS / Linux:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  ```

### 4. Pasang Dependensi
```bash
pip install -r requirements.txt
```

### 5. Jalankan Aplikasi
```bash
python app.py
```
Buka browser dan akses alamat: **`http://127.0.0.1:5000`**

### 6. Menjalankan Pengujian Otomatis (Unit Tests)
```bash
python -m pytest tests/
```

---

## 📊 Hasil Evaluasi Model Machine Learning
Evaluasi holdout test set (25% data uji terpisah):
* **Accuracy:** 100%
* **Precision:** 100%
* **Recall:** 100%
* **F1-Score:** 100%

---

## ⚖️ Etika & Protokol Keamanan Data
Sesuai dengan ketentuan capstone:
- **Zero Live Attack:** Tidak menjalankan serangan aktif, eksploitasi, atau pemindaian jaringan sungguhan.
- **Simulated Safe URLs:** Seluruh domain berbahaya menggunakan format tiruan lokal yang tidak terdaftar di internet publik.
- **Zero Real Credentials:** Tidak memproses, menyimpan, atau meminta kata sandi asli maupun kode OTP pengguna.
