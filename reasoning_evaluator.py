# src/ml/reasoning_evaluator.py
"""
Auditor Forensik NLP untuk CyberQuest AI (harmonisasi Q01 - Q11).
FOKUS: HANYA PHISHING (domain palsu, tautan/portal login palsu, permintaan
kredensial/PIN, tekanan waktu, rekayasa sosial). Tidak membahas ransomware,
malware, atau konfigurasi izin akses.

Menganalisis teks alasan/argumen siswa SETELAH keputusan diambil
(Automated Short Answer Grading). Murni Scikit-Learn (TF-IDF + Logistic
Regression), dilatih di memori saat modul di-import. Tanpa API eksternal
dan tanpa file model.

API publik (tidak berubah):
    evaluate_student_reasoning(reasoning_text, case_context=None) -> dict
    compute_human_ai_alignment(player_action_safe, player_evidences,
                               ml_risk_score, reasoning_eval) -> dict

case_context (opsional) boleh berisi {"case_id": "Q01".."Q11"} untuk
menambahkan petunjuk spesifik kasus pada umpan balik.
"""
import re
import threading

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

# ---------------------------------------------------------------------------
# 1. Preprocessing teks Bahasa Indonesia
# ---------------------------------------------------------------------------
# Kata negasi/penekanan ("tidak", "bukan", "pasti", "hanya") SENGAJA tidak
# dimasukkan sebagai stopword karena membawa sinyal penting miskonsepsi.
STOPWORDS_ID = [
    "yang", "dan", "di", "ke", "dari", "ini", "itu", "untuk", "pada", "dalam",
    "dengan", "atau", "adalah", "ialah", "saya", "aku", "kamu", "dia", "kami",
    "kita", "mereka", "nya", "sebuah", "para", "oleh", "sebagai", "akan",
    "juga", "sudah", "telah", "ada", "agar", "supaya", "sih", "deh", "dong",
    "kok", "lah", "pun", "lalu", "terus", "jadi", "maka", "bahwa", "saja",
    "sedang", "lagi", "si", "sang", "kan", "ya", "yaa", "nih", "tuh",
]

# Urutan penting: pola spesifik (multi-kata) harus berada SEBELUM pola umum.
_TERM_MAP = [
    # --- URL, email, domain ---
    (r"https?://\S+|www\.\S+", " urltoken "),
    (r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", " emailtoken "),
    (r"\.invalid\b|ekstensi invalid|akhiran invalid", " ekstensi_invalid "),
    (r"\.sch\.id\b|\bsch\.id\b", " domain_sekolah "),
    (r"\.org\b|\bdomain org\b", " domain_org "),
    (r"\bno[\s_-]?reply\b|\bnoreply\b", " noreply "),
    # --- Batas waktu ---
    (r"\b30\s*menit\b|\btiga puluh menit\b", " batas_30_menit "),
    (r"\b2\s*jam\b|\bdua jam\b", " batas_2_jam "),
    # --- Rogue AP / Evil Twin Wi-Fi ---
    (r"\bevil[\s-]?twin\b|\brogue ap\b|\bwi[\s-]?fi (?:tiruan|palsu|kembar)\b"
     r"|\bjaringan (?:tiruan|palsu|kembar)\b|\bsinyal (?:tiruan|palsu)\b"
     r"|\bssid (?:tiruan|palsu|kembar)\b|\bcaptive portal (?:palsu|tiruan)\b"
     r"|\bportal (?:login )?(?:palsu|tiruan)\b", " wifi_palsu "),
    (r"\bcaptive portal\b", " captive_portal "),
    (r"\bwi[\s-]?fi\b", " wifi "),
    # --- QR / QRIS / PIN / refund ---
    (r"\bqris palsu\b|\bqr palsu\b|\bqris fiktif\b|\bqr fiktif\b|\bkode qr palsu\b", " qr_palsu "),
    (r"\bstiker qr\w*\b|\bkode qr\b|\bqris\b|\bqr\b", " kode_qr "),
    (r"\b(?:kode |nomor )?pin\b", " kode_pin "),
    (r"\brefund\b|\bpengembalian (?:saldo|dana)\b|\bsaldo kembali\b", " refund_saldo "),
    (r"\brekening (?:pribadi|perorangan)\b", " rekening_pribadi "),
    # --- Akun administratif, data sensitif, IoT ---
    (r"\bakun admin\w*\b|\blogin admin\w*\b|\bakun administrator\b|\badmin(?:istrator)? (?:perpustakaan|katalog)\b",
     " akun_admin "),
    (r"\bdata (?:pasien|medis|kesehatan|uks)\b|\brekam medis\b|\bakun uks\b|\bdokumen pasien\b", " data_medis "),
    (r"\b(?:rekam|arsip|data) (?:konseling|bk)\b", " data_konseling "),
    # --- File unduhan sebagai umpan phishing ---
    (r"\.exe\b|\b(?:file|berkas) exe\b|\bunlock exe\b", " file_exe "),
    (r"\bmengunduh\b|\bunduh (?:alat|tool|aplikasi|file|berkas)\b|\bdownload\b", " unduh_file "),
    # --- Tautan berbagi dokumen (umpan phishing) ---
    (r"\btautan (?:terbuka|berbagi)\b|\blink (?:terbuka|berbagi)\b", " tautan_berbagi "),
    (r"\bpihak ketiga\b|\bcloud luar\b|\bportal luar\b|\bsitus luar\b", " pihak_ketiga "),
    # --- Ancaman penguncian / penyebaran ---
    (r"\b(?:akan |bakal )?(?:dikunci|diblokir|dinonaktifkan|hangus|disebar)\b", " ancaman_kunci "),
    # --- Kredensial & istilah umum ---
    (r"\bkata sandi\b|\bpassword\b|\bpasword\b|\bpassw\w*\b|\bsandi\b", " kredensial "),
    (r"\bcredential\w*\b|\bkredensial\b", " kredensial "),
    (r"\btanda hubung\b|\btanda strip\b|\btanda minus\b|\bstrip\b|\bdash\b", " tanda_hubung "),
    (r"\bphising\b|\bfishing\b|\bphishing\b", " phishing "),
    (r"\bhack\w*\b|\bdiretas\b|\bdibobol\b", " diretas "),
    (r"\bresmi\b", " resmi "),
    (r"\burgent\b|\bdarurat\b", " mendesak "),
]
_COMPILED_TERM_MAP = [(re.compile(p), r) for p, r in _TERM_MAP]
_PUNCT = re.compile(r"[^\w\s]")
_NUM = re.compile(r"\b\d+\b")
_SPACE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    t = str(text or "").lower().strip()
    for pattern, repl in _COMPILED_TERM_MAP:
        t = pattern.sub(repl, t)
    t = _PUNCT.sub(" ", t)
    t = _NUM.sub(" ", t)
    return _SPACE.sub(" ", t).strip()


# ---------------------------------------------------------------------------
# 2. Korpus latih bawaan (Q01 - Q11), diurutkan per kasus
# ---------------------------------------------------------------------------
_ANALYTICAL = [
    # Q01 - Phishing akun LMS
    "Domain pengirim bukan domain resmi sekolah dan tautan meminta kata sandi secara mendesak dalam 30 menit.",
    "Alamat pengirim memakai ekstensi .invalid yang bukan domain resmi, jadi ini pemalsuan identitas sekolah.",
    "Ada tekanan batas waktu 30 menit supaya korban panik dan tidak sempat memeriksa, itu manipulasi psikologis.",
    "Tautan mengarah ke form login di luar situs LMS resmi sehingga kredensial bisa dicuri.",
    # Q02 - Phishing pemulihan file (umpan unduhan)
    "Pesan menyuruh mengunduh unlock.exe dari domain restore-files.invalid, file dari domain tidak resmi dengan desakan pemulihan adalah umpan phishing.",
    "Domain restore-files.invalid bukan domain resmi sekolah, dan pesan mendesak saya mengunduh file serta membayar, itu jebakan rekayasa sosial.",
    "Saya tidak membuka tautan unduhan karena pengirim memakai domain invalid dan menekan dengan ancaman, lebih aman melapor ke teknisi lewat kontak resmi.",
    # Q03 - Phishing tautan berbagi dokumen
    "Tautan terbuka untuk berkas riset dikirim dari perangkat tidak dikenal dan pengirimnya tidak jelas, jadi bisa jadi tautan phishing.",
    "Pesan berbagi dokumen dengan tautan terbuka dari pengirim asing itu mencurigakan, sebelum klik saya verifikasi ke guru lewat kontak resmi.",
    "Tautan berbagi berkas riset mengarah ke halaman login luar yang meminta kredensial, domainnya tidak resmi.",
    # Q04 - Akun admin perpustakaan
    "Email mengaku tim katalog meminta login admin perpustakaan lewat domain library-secure.invalid, itu form login eksternal untuk mencuri akun administrator.",
    "Ancaman data anggota akan dikunci adalah tekanan agar admin menyerahkan kredensial, padahal domainnya tidak resmi.",
    "Sebaiknya hubungi IT lewat kontak resmi yang terpisah, jangan login di formulir luar karena akun admin katalog bisa dicuri.",
    # Q05 - Beasiswa .org
    "Domain pengirim berakhiran .org, bukan .sch.id milik sekolah atau dinas, dan memaksa verifikasi password dalam 2 jam.",
    "Beasiswa hangus dalam 2 jam adalah tekanan batas waktu, dan form password eksternal itu tanda penipuan.",
    "Sebelum mengisi formulir apa pun, saya konfirmasi ke panitia resmi dinas karena domainnya tidak resmi dan meminta kata sandi.",
    # Q06 - Data konseling
    "Email meminta login ke cloud pihak ketiga dengan domain cloud-share-public.invalid untuk melihat arsip konseling, itu pencurian akun.",
    "Rekam konseling siswa bersifat rahasia, dan ancaman data akan disebar dipakai agar guru BK memasukkan kredensial di portal luar.",
    "Tautan cloud pihak ketiga yang tidak resmi bisa membocorkan data konseling, jadi jangan klik tautan dan amankan akun.",
    # Q07 - Data medis UKS
    "Pesan meminta kirim kredensial akun UKS dan dokumen pasien dari domain health-record-fix.invalid, ini upaya mencuri data medis.",
    "Data medis siswa sangat sensitif, dan permintaan mendesak mengirim password akun UKS lewat pesan itu tidak sah.",
    "Pembaruan data medis seharusnya diverifikasi langsung ke koordinator UKS, bukan lewat domain luar yang meminta kata sandi.",
    # Q08 - IoT parkir
    "Portal campus-gate-cloud.invalid adalah pihak ketiga yang tidak resmi dan meminta password teknisi untuk mengaktifkan palang parkir.",
    "Kredensial teknisi untuk gerbang tidak boleh dikirim ke portal luar, itu kemungkinan halaman login palsu untuk mencuri akun teknisi.",
    "Saya cek langsung ke IT lewat kontak resmi karena permintaan password teknisi itu datang dari domain tidak resmi.",
    # Q09 - QR donasi
    "Stiker QR donasi ditempel menutupi kode asli dan mengarah ke rekening pribadi, bukan rekening yayasan, jadi itu QR palsu.",
    "Kode QR meminta input PIN dan domain donasi-masjid.invalid tidak resmi, QRIS asli tidak pernah meminta kode PIN.",
    "Hentikan pemakaian QR, copot stiker pengganti, dan umumkan klarifikasi karena rekening tujuan bukan milik masjid.",
    # Q10 - QRIS kantin
    "Pesan transaksi gagal menyuruh pindai ulang dan memasukkan PIN untuk refund saldo, itu penipuan QRIS karena PIN bersifat rahasia.",
    "Domain qris-merchant-check.invalid bukan milik bank, dan klaim refund fiktif dipakai untuk mendapatkan kode PIN kasir.",
    "Status transaksi seharusnya dicek lewat aplikasi resmi merchant bank, bukan lewat tautan yang meminta PIN.",
    # Q11 - Evil Twin Wi-Fi
    "SSID EVENT-STAFF adalah evil twin, jaringan wifi tiruan yang memancing panitia memasukkan akun sekolah di captive portal palsu.",
    "Captive portal event-wifi-login.invalid meminta login akun sekolah, itu portal palsu; gunakan jaringan resmi sekolah.",
    "Ada dua sinyal wifi dengan nama mirip, jaringan tiruan bisa mencuri kredensial lewat halaman login palsu, jadi jangan masukkan akun di portal itu.",
]

_INTUITIVE = [
    "Kelihatannya mencurigakan.",
    "Saya rasa ini penipuan.",
    "Bahasanya aneh menurut saya.",
    "Takut akun kena hack.",
    "Feeling saya tidak beres.",
    "Firasat saya bilang ini bahaya.",
    "Kayaknya ini bohongan deh.",
    "Pokoknya terasa tidak aman.",
    "Entah kenapa saya curiga sama pesan ini.",
    "Sepertinya ini hoaks atau penipuan.",
    "Saya takut kalau diklik nanti bahaya.",
    "Menurut saya sih mencurigakan saja.",
    "Rasanya ada yang janggal tapi saya tidak tahu apa.",
    "Mungkin ini penipuan, saya tidak yakin.",
    "Pesan pemulihan ini terasa mencurigakan, takut kena tipu.",
    "Feeling saya pesan di komputer lab ini jebakan.",
    "Filenya terasa berbahaya, saya takut saja.",
    "Kayaknya datanya bisa bocor, saya khawatir.",
    "Takut berkas penelitian disalahgunakan orang.",
    "Rasanya akun admin perpustakaan mau dibobol.",
    "Saya merasa beasiswa ini terlalu bagus, curiga saja.",
    "Khawatir data konseling anak-anak bocor, firasat buruk.",
    "Data UKS rasanya tidak aman, saya takut.",
    "Palang parkirnya terasa aneh, mungkin ada yang iseng.",
    "Stikernya kelihatan mencurigakan, entah kenapa.",
    "Kayaknya transaksi ini penipuan, firasat saja.",
    "Wifinya terasa tidak beres, saya curiga.",
    "Pokoknya saya merasa ini jebakan.",
    "Saya tidak tenang dengan situasi ini, jadi saya hindari.",
    "Takut kalau terjadi hal buruk pada akun sekolah.",
    "Terlihat seperti spam, firasat saja.",
    "Mungkin ada hacker, saya cuma merasa begitu.",
    "Saya waspada saja karena rasanya tidak aman.",
    "Menurut saya ini sepertinya berbahaya tapi tidak tahu alasannya.",
    "Perasaan saya tidak enak sama email ini.",
    "Perasaan saya ada yang janggal dan tidak beres.",
    "Saya merasa ragu dan tidak yakin dengan pesan ini.",
    "Hati saya bilang ini berbahaya dan mencurigakan.",
    "Saya was-was dan curiga saja melihat situasi ini.",
]

_MISCONCEPTION = [
    # Q01
    "Pengirimnya pakai no-reply, jadi pasti penipuan.",
    "Domainnya ada tanda hubung -, makanya ini phishing.",
    "Nama Edukasi LMS sudah pasti resmi, jadi pesan ini aman.",
    "Salam Halo Andi itu mencurigakan karena formatnya salah.",
    "Email noreply pasti spam karena tidak bisa dibalas.",
    # Q02
    "File exe dari teknisi pasti aman karena namanya unlock.",
    "Pesan minta unduh file itu biasa untuk pemulihan, jadi aman diklik.",
    "Domain restore-files ada kata restore jadi pasti resmi.",
    # Q03
    "Tautan berbagi berkas itu normal, jadi aman diklik.",
    "Dibagikan dari perangkat sekolah pasti aman, tidak perlu dicek pengirimnya.",
    "Tautan terbuka itu wajar untuk berbagi riset, bukan phishing.",
    # Q04
    "Email dari tim katalog pasti resmi karena menyebut nama perpustakaan.",
    "Ancaman akun dikunci itu hal biasa, jadi login saja di formulir itu.",
    "Domain library-secure ada kata secure jadi pasti aman.",
    # Q05
    "Domain .org itu lembaga nonprofit jadi pasti resmi dan aman.",
    "Beasiswa dari dinas selalu lewat email, jadi tidak perlu dikonfirmasi.",
    "Batas waktu 2 jam itu wajar untuk pendaftaran, bukan tanda penipuan.",
    # Q06
    "Cloud pihak ketiga pasti aman karena pakai https dan gembok.",
    "Tautan berisi kata share public itu fitur biasa, bukan ancaman.",
    "Guru BK boleh login di portal luar karena demi keamanan data.",
    # Q07
    "Permintaan data pasien UKS itu wajar karena memang untuk pembaruan.",
    "Nama health record membuktikan pesan ini dari sistem kesehatan resmi.",
    "Domain health-record-fix ada tanda hubung jadi pasti palsu.",
    # Q08
    "Teknisi memang biasa minta password jadi aman diberikan.",
    "Palang parkir tidak bisa diretas karena cuma alat mekanis biasa.",
    "Portal cloud itu resmi karena memakai nama kampus di alamatnya.",
    # Q09
    "Stiker QR yang tertempel di masjid pasti resmi.",
    "Kode PIN memang diminta untuk donasi, jadi itu normal.",
    "Rekening pribadi pengurus itu tidak masalah karena niatnya baik.",
    # Q10
    "Refund memang butuh PIN, jadi permintaan ini wajar.",
    "Pesan dari qris merchant check pasti resmi karena ada nama QRIS.",
    "Kasir wajib memindai ulang kalau transaksi gagal, itu prosedur biasa.",
    # Q11
    "Semua jaringan wifi di aula pasti aman karena di lingkungan sekolah.",
    "Nama EVENT-STAFF sama dengan acara kami, jadi jaringan itu pasti resmi.",
    "Halaman login wifi itu biasa, tidak mungkin palsu.",
]

TRAIN_TEXTS = _ANALYTICAL + _INTUITIVE + _MISCONCEPTION
TRAIN_LABELS = (
    ["analytical_strong"] * len(_ANALYTICAL)
    + ["intuitive_guess"] * len(_INTUITIVE)
    + ["misconception"] * len(_MISCONCEPTION)
)

TIER_META = {
    "analytical_strong": {"label": "Analitis & Berbasis Bukti", "level": 1, "multiplier": 1.0},
    "intuitive_guess": {"label": "Tebakan Intuitif", "level": 2, "multiplier": 0.5},
    "misconception": {"label": "Miskonsepsi Forensik", "level": 3, "multiplier": 0.2},
}

# ---------------------------------------------------------------------------
# 3. Pipeline: TF-IDF (1,2)-gram + Logistic Regression
# ---------------------------------------------------------------------------
_pipeline = None
_lock = threading.Lock()


def _build_pipeline() -> Pipeline:
    pipe = Pipeline([
        ("tfidf", TfidfVectorizer(
            preprocessor=normalize_text,
            ngram_range=(1, 2),
            stop_words=STOPWORDS_ID,
            sublinear_tf=True,
            min_df=1,
        )),
        ("clf", LogisticRegression(C=10.0, max_iter=1000, class_weight="balanced")),
    ])
    pipe.fit(TRAIN_TEXTS, TRAIN_LABELS)
    return pipe


def get_pipeline() -> Pipeline:
    """Kembalikan pipeline ter-cache; latih jika belum ada (thread-safe)."""
    global _pipeline
    if _pipeline is None:
        with _lock:
            if _pipeline is None:
                _pipeline = _build_pipeline()
    return _pipeline


# ---------------------------------------------------------------------------
# 4. Deteksi konsep (untuk umpan balik; bukan penentu kelas)
#    Dijalankan pada teks ter-normalisasi. Konsep spesifik didahulukan.
# ---------------------------------------------------------------------------
_CONCEPT_PATTERNS = {
    "lampiran_unduhan_mencurigakan": r"file_exe|unduh_file|lampiran",
    "tautan_berbagi_palsu": r"tautan_berbagi|perangkat (?:asing|tidak dikenal)|pengirim (?:asing|tidak dikenal)",
    "transaksi_qris_pin": r"kode_qr|qr_palsu|kode_pin|refund_saldo|rekening_pribadi|rekening tujuan|rekening yayasan",
    "jaringan_wifi_palsu": r"wifi_palsu|captive_portal|ssid|rogue",
    "akun_data_sensitif": r"akun_admin|data_medis|data_konseling|data anggota|teknisi|data riset|berkas penelitian",
    "domain_anomali": r"domain|ekstensi_invalid|alamat pengirim|pengirim palsu|bukan milik (?:sekolah|bank|masjid|yayasan)",
    "kredensial_urgensi": (r"kredensial.*(mendesak|batas_30_menit|batas_2_jam|tenggat|waktu|ancaman_kunci)"
                           r"|(mendesak|batas_30_menit|batas_2_jam|tenggat|ancaman_kunci).*kredensial"),
    "permintaan_kredensial": r"kredensial|akun_admin",
    "tekanan_waktu": r"batas_30_menit|batas_2_jam|mendesak|tenggat|batas waktu|urgensi|desakan|ancaman_kunci",
    "tautan_eksternal": r"urltoken|tautan|link|form login|halaman login|situs palsu|login eksternal|pihak_ketiga|portal|formulir luar",
    "manipulasi_psikologis": r"manipulasi|panik|memancing|tekanan sosial",
    "rekayasa_sosial": r"rekayasa sosial|mengaku|menyamar|mengatasnamakan|berpura|pemalsuan identitas|meniru",
}
_COMPILED_CONCEPTS = {k: re.compile(p) for k, p in _CONCEPT_PATTERNS.items()}

_CONCEPT_LABELS = {
    "lampiran_unduhan_mencurigakan": "file/unduhan dari pengirim atau domain tidak resmi",
    "tautan_berbagi_palsu": "tautan berbagi dari pengirim atau perangkat tidak dikenal",
    "transaksi_qris_pin": "QR/QRIS palsu dan permintaan PIN",
    "jaringan_wifi_palsu": "jaringan Wi-Fi tiruan (evil twin / captive portal palsu)",
    "akun_data_sensitif": "akun administratif atau data sensitif (medis, konseling, anggota, IoT)",
    "domain_anomali": "domain pengirim yang tidak resmi",
    "kredensial_urgensi": "permintaan kata sandi yang disertai desakan",
    "permintaan_kredensial": "permintaan kredensial",
    "tekanan_waktu": "tekanan batas waktu",
    "tautan_eksternal": "tautan/portal login eksternal",
    "manipulasi_psikologis": "manipulasi psikologis",
    "rekayasa_sosial": "rekayasa sosial (menyamar sebagai pihak resmi)",
}

_MISCONCEPTION_PATTERNS = {
    "salah_noreply": r"noreply",
    "salah_tanda_hubung": r"tanda_hubung",
    "salah_nama_lms": r"(?:kata|nama)\s+(?:edukasi\s+)?lms|nama lembaga|sistem lms",
    "salah_format_salam": r"salam|halo andi|nama depan",
    "salah_nama_resmi": r"(?:nama|kata|atas nama)\s+(?:masjid|yayasan|sekolah|bank|kantin|beasiswa|dinas|perpustakaan|panitia|kampus|health|merchant)|menyebut nama|ada nama|memakai nama|ada logo",
    "salah_kata_secure": r"kata secure|ada secure|kata aman|kata safe",
    "salah_gembok_https": r"gembok|\bhttps\b|\bssl\b",
    "salah_domain_org": r"domain_org.*(aman|resmi|nonprofit|lembaga)|org.*(pasti|berarti).*(resmi|aman)",
    "salah_exe_aman": r"file_exe.*(aman|resmi|biasa|normal|pasti)",
    "salah_tautan_berbagi": r"tautan_berbagi.*(aman|wajar|biasa|normal|pasti|bukan phishing)|(dibagikan|berbagi).*(aman|pasti)",
    "salah_pin_wajar": r"kode_pin.*(wajar|normal|biasa|aman|perlu|memang|syarat)|refund_saldo.*(wajar|normal|resmi|butuh|memang)",
    "salah_teknisi_wajar": r"teknisi.*(biasa|wajar|boleh|pasti|aman)|(biasa|wajar|boleh).*teknisi",
    "salah_qr_resmi": r"(kode_qr|stiker).*(tertempel|ditempel|dipasang|pasti).*(resmi|aman|sah)|kode_qr.*pasti resmi",
    "salah_rekening_pribadi": r"rekening_pribadi.*(tidak masalah|wajar|boleh|aman)",
    "salah_wifi_aman": r"wifi.*(pasti|otomatis|selalu).*(aman|resmi)|(semua|setiap) (jaringan|wifi).*aman|login wifi.*(biasa|tidak mungkin palsu)|halaman login.*tidak mungkin palsu",
}
_COMPILED_MISCONCEPTIONS = {k: re.compile(p) for k, p in _MISCONCEPTION_PATTERNS.items()}

_MISCONCEPTION_FEEDBACK = {
    "salah_noreply": "Awalan 'no-reply' adalah standar sistem otomatis yang sah dan bukan bukti penipuan.",
    "salah_tanda_hubung": "Tanda hubung (-) pada domain sangat umum dan bukan indikator ancaman; periksa ekstensi dan pemilik domainnya.",
    "salah_nama_lms": "Nama seperti 'Edukasi LMS' mudah dipalsukan; keaslian ditentukan oleh domain pengirim, bukan nama tampilan.",
    "salah_format_salam": "Gaya salam bukan bukti ancaman; fokuslah pada domain, tautan, dan permintaan data sensitif.",
    "salah_nama_resmi": "Nama lembaga, logo, atau merek yang tampil mudah ditiru penyerang; keaslian dilihat dari domain, rekening, dan saluran resmi.",
    "salah_kata_secure": "Kata seperti 'secure' atau 'safe' pada nama domain tidak menjamin keamanan; penyerang sering memakainya untuk menipu.",
    "salah_gembok_https": "Gembok/HTTPS hanya berarti koneksi terenkripsi, bukan bahwa situsnya terpercaya; situs phishing pun bisa memakai HTTPS.",
    "salah_domain_org": "Ekstensi .org tidak membuktikan keabsahan; bandingkan dengan domain resmi sekolah/dinas (misalnya .sch.id atau .go.id).",
    "salah_exe_aman": "File unduhan dari domain atau pengirim tidak resmi adalah umpan phishing meskipun namanya terdengar membantu; verifikasi ke teknisi lewat kontak resmi.",
    "salah_tautan_berbagi": "Tautan berbagi dari pengirim atau perangkat yang tidak dikenal bisa mengarah ke halaman login palsu; verifikasi pengirimnya lebih dulu.",
    "salah_pin_wajar": "PIN bersifat rahasia dan tidak pernah diminta oleh layanan pembayaran resmi, termasuk untuk refund atau donasi.",
    "salah_teknisi_wajar": "Teknisi resmi tidak meminta kata sandi lewat pesan atau portal luar; verifikasi lewat kontak resmi.",
    "salah_qr_resmi": "Stiker QR fisik mudah ditempel menimpa kode asli; periksa nama penerima dan rekening tujuan sebelum membayar.",
    "salah_rekening_pribadi": "Donasi institusi seharusnya masuk ke rekening resmi lembaga, bukan rekening pribadi, seberapa baik pun niatnya.",
    "salah_wifi_aman": "Wi-Fi di lingkungan sekolah tidak otomatis aman; nama jaringan bisa ditiru (evil twin), jadi jangan memasukkan akun di portal login yang tidak dikenal.",
    "salah_kesimpulan_aman": "Hati-hati! Kesimpulanmu menganggap pesan/domain mencurigakan ini aman atau menyarankan langsung memasukkan kredensial/klik tautan. Domain tidak resmi (seperti .invalid) tidak pernah aman untuk login.",
}

# Pola polaritas berbahaya: menyimpulkan indikator phishing sebagai "aman" atau menyuruh langsung klik/isi kredensial
# (dengan negative lookbehind agar kalimat larangan seperti "jangan langsung klik" / "tidak aman" TIDAK ikut kena)
_FATAL_SAFE_PATTERNS = [
    re.compile(r"(?<!tidak )(?<!nggak )(?<!gak )(?<!bukan )(?<!belum )\b(?:jadi|berarti|pasti|terbukti)\s+aman\b", re.I),
    re.compile(r"(?<!jangan )(?<!tidak )(?<!hindari )\b(?:langsung|boleh|silakan)\s+(?:klik|masukkan|masukin|isi|kirim|login|unduh)\s+(?:kredensial|kode_pin|tautan|link|akun|file|saja)?", re.I),
    re.compile(r"\b(?:pakai|memakai|pake)\s+domain\s+resmi[^.,;]*(?:ekstensi_invalid|domain_org)\b", re.I),
]

# Kata kerja / konjungsi penalaran alami Bahasa Indonesia (formal & santai) untuk membedakan kalimat asli vs keyword stuffing
_REASONING_STRUCTURE_WORDS = {
    "karena", "sebab", "soalnya", "karna", "sehingga", "makanya", "maka", "jadi", "berarti",
    "bukan", "tidak", "nggak", "gak", "ga", "jangan", "belum", "tanpa", "padahal", "meski", "walaupun", "tapi", "tetapi", "namun",
    "meminta", "minta", "menyuruh", "nyuruh", "memaksa", "mendorong", "mengarah", "menuju",
    "memakai", "pakai", "pake", "menggunakan", "gunakan", "mengaku", "meniru", "menempel", "ditempel",
    "harus", "sebaiknya", "mending", "lebih", "baik", "perlu", "wajib",
    "konfirmasi", "verifikasi", "tanya", "hubungi", "lapor", "melapor", "cek", "periksa", "hindari", "abaikan", "copot", "hentikan",
    "agar", "supaya", "untuk", "buat", "kalau", "jika", "bila", "saat", "ketika", "sebelum", "setelah",
    "bisa", "dapat", "berisiko", "berbahaya", "mencurigakan", "aneh", "palsu", "asing", "tipuan", "jebakan",
}


def _has_fatal_safe_conclusion(raw_lower: str, norm: str) -> bool:
    combined = f"{raw_lower} {norm}"
    return any(rx.search(combined) for rx in _FATAL_SAFE_PATTERNS)


# Kosakata kata umum Bahasa Indonesia + istilah keamanan untuk memvalidasi apakah input adalah bahasa manusia yang bermakna (bukan asal ketik / gibberish)
_VALID_ID_VOCAB = _REASONING_STRUCTURE_WORDS | {
    "domain", "email", "alamat", "pengirim", "tautan", "link", "url", "situs", "web", "portal", "halaman",
    "akun", "password", "sandi", "kata", "pin", "otp", "kredensial", "login", "masuk", "data", "informasi",
    "sekolah", "guru", "siswa", "admin", "administrator", "teknisi", "petugas", "panitia", "it", "bk", "uks", "kantin", "perpus", "perpustakaan", "masjid",
    "pesan", "surat", "formulir", "form", "file", "berkas", "dokumen", "unduh", "download", "lampiran", "aplikasi",
    "waktu", "menit", "jam", "batas", "segera", "darurat", "urgent", "ancaman", "diblokir", "dikunci", "hangus", "dihapus", "disebar",
    "resmi", "asli", "sah", "benar", "aman", "valid", "jelas", "wajar", "biasa",
    "palsu", "tiruan", "fiktif", "bohong", "hoaks", "penipuan", "phishing", "scam", "jebakan", "bahaya", "berbahaya", "curiga", "mencurigakan", "janggal", "aneh", "asing", "salah",
    "stiker", "qr", "qris", "kode", "rekening", "pribadi", "yayasan", "bank", "saldo", "refund", "uang", "dana", "bayar", "pembayaran", "donasi", "beasiswa",
    "wifi", "jaringan", "sinyal", "ssid", "internet", "perangkat", "komputer", "lab", "server", "parkir", "palang", "gerbang",
    "ini", "itu", "yang", "dan", "di", "ke", "dari", "pada", "dalam", "untuk", "dengan", "atau", "adalah",
    "saya", "aku", "kita", "kami", "mereka", "dia", "kamu", "anda", "orang", "pihak", "luar", "ketiga",
    "ada", "tidak", "bukan", "jangan", "belum", "sudah", "telah", "akan", "bisa", "dapat", "harus", "perlu", "boleh", "mau", "ingin",
    "lihat", "buka", "klik", "isi", "kirim", "bagikan", "simpan", "hapus", "tolak", "cek", "periksa", "tanya", "lapor", "hubungi", "konfirmasi", "verifikasi",
}

_GIBBERISH_CONSONANT_RE = re.compile(r"[bcdfghjklmnpqrstvwxyz]{5,}", re.I)
_VOWEL_RE = re.compile(r"[aiueo]", re.I)


def _is_gibberish_or_nonsense(raw_text: str, norm_text: str, detected_concepts: list) -> bool:
    """Deteksi ketikan ngasal (keyboard mashing seperti 'iiubkanbdkjbvsavds ksdljhoiauhoiuh') atau kalimat tanpa makna relevan."""
    alpha_tokens = re.findall(r"[a-zA-Z]{2,}", raw_text.lower())
    if len(alpha_tokens) < 2:
        return True

    # Cek berapa token yang punya deretan konsonan mustahil (>=5 konsonan beruntun) atau rasio vokal tidak wajar
    gibberish_tokens = 0
    recognized_words = 0
    for tok in alpha_tokens:
        if tok in _VALID_ID_VOCAB:
            recognized_words += 1
            continue
        vowels = len(_VOWEL_RE.findall(tok))
        ratio = vowels / max(1, len(tok))
        if _GIBBERISH_CONSONANT_RE.search(tok) or len(tok) >= 15 or ratio < 0.15 or ratio > 0.80:
            gibberish_tokens += 1

    # Jika ada kata gibberish mencolok atau mayoritas kata tidak dikenali dalam Bahasa Indonesia/keamanan
    if gibberish_tokens >= 1 and recognized_words < 2:
        return True
    if gibberish_tokens / max(1, len(alpha_tokens)) >= 0.35:
        return True
    # Minimal harus ada >= 2 kata Bahasa Indonesia/keamanan yang sah
    if recognized_words < 2 and not detected_concepts:
        return True
    return False
def _is_keyword_stuffing(raw_text: str) -> bool:
    tokens = re.findall(r"[a-zA-Z0-9_]+", raw_text.lower())
    if len(tokens) < 3:
        return False
    # Hitung kata penghubung/kerja pembentuk kalimat penalaran
    struct_hits = sum(1 for t in tokens if t in _REASONING_STRUCTURE_WORDS)
    # Jika punya >= 4 token tapi 0 kata penghubung/kerja (sekadar deretan kata kunci seperti "domain resmi invalid password phishing")
    if len(tokens) >= 4 and struct_hits == 0:
        return True
    # Rasio duplikasi kata berlebih (spam kata yang sama berulang)
    if len(tokens) >= 5 and (len(set(tokens)) / len(tokens)) < 0.45:
        return True
    return False

# Petunjuk bukti per kasus (dipakai bila case_context berisi case_id).
CASE_HINTS = {
    "Q01": "periksa domain pengirim, permintaan kata sandi, dan batas waktu 30 menit",
    "Q02": "periksa domain pengirim, ajakan mengunduh file, dan desakan pembayaran/pemulihan",
    "Q03": "periksa pengirim tautan berbagi, perangkat asal, dan apakah tautan meminta login",
    "Q04": "periksa domain 'tim katalog', form login eksternal, dan ancaman penguncian data anggota",
    "Q05": "bandingkan domain .org dengan domain resmi sekolah/dinas dan tekanan batas waktu 2 jam",
    "Q06": "periksa domain cloud pihak ketiga dan portal luar untuk arsip konseling",
    "Q07": "periksa domain pengirim serta permintaan kredensial akun dan data medis",
    "Q08": "periksa portal pihak ketiga dan permintaan password teknisi",
    "Q09": "periksa stiker QR, rekening tujuan, dan permintaan PIN",
    "Q10": "periksa domain merchant, klaim refund, dan permintaan PIN",
    "Q11": "periksa SSID tiruan, captive portal, dan permintaan login akun sekolah",
}


def _detect_concepts(norm: str) -> list:
    found = [c for c, rx in _COMPILED_CONCEPTS.items() if rx.search(norm)]
    if "kredensial_urgensi" in found and "permintaan_kredensial" in found:
        found.remove("permintaan_kredensial")
    return found


def _detect_misconceptions(norm: str) -> list:
    return [c for c, rx in _COMPILED_MISCONCEPTIONS.items() if rx.search(norm)]


# ---------------------------------------------------------------------------
# 5. Umpan balik diagnosis
# ---------------------------------------------------------------------------
def _case_hint(case_context) -> str:
    cid = str((case_context or {}).get("case_id", "")).upper()
    return CASE_HINTS.get(cid, "")


def _build_feedback(tier: str, concepts: list, misconceptions: list, case_context=None) -> str:
    hint = _case_hint(case_context)
    if tier == "analytical_strong":
        if concepts:
            names = ", ".join(_CONCEPT_LABELS[c] for c in concepts[:3])
            return (f"Analisis yang kuat. Kamu menunjuk bukti teknis nyata, yaitu {names}. "
                    "Pertahankan kebiasaan menyebut bukti konkret seperti ini.")
        return "Analisis yang kuat dan berbasis bukti. Pertahankan kebiasaan menyebut indikator teknis yang konkret."
    if tier == "intuitive_guess":
        base = ("Instingmu sudah waspada, tetapi alasanmu belum menyebut bukti konkret. "
                "Coba tunjuk indikator spesifik yang bisa diverifikasi")
        return base + (f": {hint}." if hint else
                       ": domain pengirim, ke mana tautan mengarah, permintaan data sensitif (kata sandi/PIN), dan tekanan waktu.")
    parts = [_MISCONCEPTION_FEEDBACK[m] for m in misconceptions[:2]] or [
        "Alasanmu menyoroti hal yang bukan bukti ancaman yang sebenarnya."]
    tail = (f" Alihkan perhatian ke bukti yang benar: {hint}." if hint else
            " Alihkan perhatian ke bukti yang benar: domain tidak resmi, tautan atau portal eksternal, "
            "permintaan kata sandi/PIN, dan tekanan waktu.")
    return " ".join(parts) + tail


# ---------------------------------------------------------------------------
# 6. Fungsi utama
# ---------------------------------------------------------------------------
def evaluate_student_reasoning(reasoning_text: str, case_context: dict = None) -> dict:
    """Klasifikasikan kualitas nalar siswa dan hasilkan diagnosis edukatif."""
    text = str(reasoning_text or "").strip()
    norm = normalize_text(text)

    if len(norm) < 3:
        meta = TIER_META["intuitive_guess"]
        return {
            "quality_tier": "intuitive_guess",
            "tier_label": meta["label"],
            "tier_level": meta["level"],
            "confidence_score": 0.0,
            "detected_concepts": [],
            "feedback_diagnosis": "Alasanmu terlalu singkat untuk dianalisis. Jelaskan bukti konkret yang kamu temukan.",
            "score_bonus_multiplier": meta["multiplier"],
        }

    pipe = get_pipeline()
    proba = pipe.predict_proba([text])[0]
    classes = list(pipe.classes_)
    best = max(range(len(classes)), key=lambda i: proba[i])
    tier = str(classes[best])
    conf = round(float(proba[best]) * 100, 1)

    concepts = _detect_concepts(norm)
    misconceptions = _detect_misconceptions(norm)

    # Guardrail 0: Tolak ketikan ngasal / gibberish (keyboard mashing) atau teks tidak bermakna -> Skor 0!
    if _is_gibberish_or_nonsense(text, norm, concepts):
        hint = _case_hint(case_context)
        tail = f" Fokuslah menjelaskan: {hint}." if hint else ""
        return {
            "quality_tier": "invalid_gibberish",
            "tier_label": "Tidak Valid / Asal Ketik",
            "tier_level": 4,
            "confidence_score": 0.0,
            "detected_concepts": [],
            "feedback_diagnosis": (
                "Alasan yang kamu masukkan tidak valid (berupa ketikan acak atau belum mengandung kalimat analisis keamanan yang dapat dipahami)."
                f"{tail}"
            ),
            "score_bonus_multiplier": 0.0,
        }

    # Guardrail 1: Deteksi polaritas salah konsep fatal (mis. "karena .invalid jadi aman langsung masukkan password")
    if _has_fatal_safe_conclusion(text.lower(), norm):
        if "salah_kesimpulan_aman" not in misconceptions:
            misconceptions.insert(0, "salah_kesimpulan_aman")
        tier = "misconception"
        conf = max(conf, 86.0)
    # Guardrail 2: Jika pola miskonsepsi eksplisit terdeteksi, jangan sampai tertutup skor buzzword TF-IDF
    elif misconceptions and tier == "analytical_strong":
        tier = "misconception"
        conf = max(conf, 78.0)
    # Guardrail 3: Anti-Keyword-Stuffing (mencegah deretan kata kunci tanpa kalimat penalaran mendapat skor penuh)
    elif _is_keyword_stuffing(text):
        tier = "intuitive_guess"
        meta = TIER_META[tier]
        hint = _case_hint(case_context)
        tail = f" Contohnya jelaskan: {hint}." if hint else ""
        return {
            "quality_tier": tier,
            "tier_label": "Daftar Kata Kunci (Belum Berupa Alasan)",
            "tier_level": meta["level"],
            "confidence_score": 82.0,
            "detected_concepts": concepts,
            "feedback_diagnosis": (
                "Kamu hanya menuliskan deretan istilah/kata kunci tanpa membentuk kalimat alasan. "
                f"Jelaskan dalam 1–2 kalimat singkat mengapa bukti tersebut mencurigakan dan tindakan aman yang diambil.{tail}"
            ),
            "score_bonus_multiplier": meta["multiplier"],
        }

    meta = TIER_META[tier]
    return {
        "quality_tier": tier,
        "tier_label": meta["label"],
        "tier_level": meta["level"],
        "confidence_score": conf,
        "detected_concepts": concepts,
        "feedback_diagnosis": _build_feedback(tier, concepts, misconceptions, case_context),
        "score_bonus_multiplier": meta["multiplier"],
    }


# ---------------------------------------------------------------------------
# 7. Human-AI Decision Alignment (tidak berubah)
# ---------------------------------------------------------------------------
def compute_human_ai_alignment(player_action_safe: bool, player_evidences: list,
                               ml_risk_score: float, reasoning_eval: dict) -> dict:
    """Bandingkan keputusan siswa dengan penilaian risiko model AI."""
    evidences = list(player_evidences or [])
    tier_level = int((reasoning_eval or {}).get("tier_level", 3))
    risk = float(ml_risk_score or 0.0)

    ai_high = risk >= 70.0
    strong_human = bool(player_action_safe) and (tier_level == 1 or len(evidences) >= 3)

    if tier_level >= 4:
        status, title = "unverified_guess", "Tebakan Tanpa Alasan Valid"
        desc = (f"AI mendeteksi ancaman tinggi ({risk:.0f}%), namun alasan yang kamu tulis tidak valid / asal ketik. "
                "Keputusan keamanan harus didasari analisis bukti yang benar, bukan sekadar menebak pilihan.")
    elif ai_high and player_action_safe and tier_level == 1:
        status, title = "synergy", "Sinergi Sempurna"
        desc = (f"AI menilai risiko tinggi ({risk:.0f}%), kamu mengambil tindakan aman, dan alasanmu berbasis bukti konkret. "
                "Penilaian manusia dan AI selaras.")
    elif ai_high and player_action_safe:
        status, title = "partial_alignment", "Tindakan Aman, Alasan Perlu Diperkuat"
        desc = (f"Tindakanmu sudah aman selaras dengan deteksi AI ({risk:.0f}%), namun argumen alasanmu belum menyebut bukti teknis spesifik.")
    elif ai_high and not player_action_safe:
        status, title = "negligence_warning", "Peringatan Kelalaian"
        desc = (f"AI mendeteksi pola ancaman tinggi ({risk:.0f}%), tetapi tindakanmu tidak melindungi akun. "
                "Periksa kembali bukti sebelum bertindak.")
    elif strong_human:
        status, title = "human_superiority", "Human Superiority"
        desc = (f"AI hanya menilai risiko {risk:.0f}%, tetapi ketelitianmu menangkap bukti teknis "
                "yang luput dari model. Analisis manusia unggul di kasus ini.")
    elif player_action_safe:
        status, title = "partial_alignment", "Keselarasan Parsial"
        desc = (f"Tindakanmu aman dan AI menilai risiko {risk:.0f}%, namun dukungan bukti dan alasanmu "
                "masih bisa diperkuat.")
    else:
        status, title = "needs_review", "Perlu Peninjauan"
        desc = (f"AI menilai risiko {risk:.0f}% dan tindakanmu belum aman. "
                "Tinjau kembali bukti dan pilihan tindakan.")

    return {
        "alignment_status": status,
        "alignment_title": title,
        "alignment_description": desc,
        "ml_risk_score": round(risk, 1),
        "player_action_safe": bool(player_action_safe),
        "evidence_count": len(evidences),
        "reasoning_tier_level": tier_level,
    }


# Latih saat import agar pemanggilan pertama tidak lambat.
try:
    get_pipeline()
except Exception as _e:  # pragma: no cover
    print(f"[ReasoningEvaluator] Gagal melatih pipeline saat import: {_e}")
