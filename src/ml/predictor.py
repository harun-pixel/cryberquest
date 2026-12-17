import os
import joblib
import re

MODEL_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "models",
    "phishing_pipeline.joblib",
)

_cached_pipeline = None


def clean_ocr_noise(value: str) -> str:
    """Bersihkan artefak UI hasil OCR screenshot (WA/SMS/Email) & satukan kembali URL yang terpecah spasi."""
    text = str(value or "")
    # Satukan URL yang patah karena spasi hasil OCR (misal: "https : // bit . ly / hadiah")
    text = re.sub(r"https?\s*:\s*/\s*/\s*", "https://", text, flags=re.I)
    text = re.sub(r"(https?://[a-z0-9-]+)\s*\.\s*([a-z]{2,10})", r"\1.\2", text, flags=re.I)
    text = re.sub(r"\b(bit|tinyurl|cutt|s)\s*\.\s*(ly|com|id)\s*/\s*([a-z0-9_-]+)", r"\1.\2/\3", text, flags=re.I)
    # Hapus noise status bar / UI chat umum pada hasil tangkapan layar HP
    text = re.sub(r"\b(?:diteruskan berkali-kali|ketik pesan|ketik pesan\.\.\.|balas|teruskan|online|mengetik\.\.\.)\b", " ", text, flags=re.I)
    text = re.sub(r"(?m)^\s*(?:\d{1,2}[:.]\d{2}\s*(?:am|pm|wib|wita|wit)?|\d{1,3}%|4g|5g|lte|volte)\s*$", " ", text, flags=re.I)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def normalize_text(value: str) -> str:
    """Normalize noisy Indonesian/English messages while preserving security cues and domain signals."""
    text = clean_ocr_noise(value).lower().strip()
    text = re.sub(r"https?://[^\s/$.?#].[^\s]*\.sch\.id[^\s]*", " TOKEN_DOMAIN_SCH_RESMI ", text)
    text = re.sub(r"https?://[^\s/$.?#].[^\s]*\.go\.id[^\s]*", " TOKEN_DOMAIN_GOV_RESMI ", text)
    text = re.sub(r"https?://[^\s/$.?#].[^\s]*\.(?:invalid|xyz|top|freehost|site|me|live|cc|tk)[^\s]*", " TOKEN_DOMAIN_MENCURIGAKAN ", text)
    text = re.sub(r"https?://\S+|www\.\S+", " URLTOKEN ", text)
    text = re.sub(r"[\w.+-]+@[\w.-]+\.(?:sch\.id|go\.id)", " EMAIL_RESMI_TOKEN ", text)
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", " EMAILTOKEN ", text)
    text = re.sub(r"\d+", " NUMTOKEN ", text)
    return re.sub(r"\s+", " ", text).strip()


def load_pipeline():
    """Memuat pipeline model ML dari file joblib jika ada."""
    global _cached_pipeline
    if _cached_pipeline is not None:
        return _cached_pipeline

    if os.path.exists(MODEL_PATH):
        try:
            _cached_pipeline = joblib.load(MODEL_PATH)
            return _cached_pipeline
        except Exception as e:
            print(f"[ML Predictor] Gagal memuat model joblib: {e}")
            return None
    return None


AI_LAB_PRESETS = [
    {
        "id": "lms_phishing",
        "title": "🚨 Phishing Akun LMS",
        "category": "Ancaman Tinggi",
        "text": "Pemberitahuan darurat: Akun Edukasi LMS Anda akan dinonaktifkan dalam 30 menit karena pembaruan sistem keamanan. Segera verifikasi kata sandi Anda melalui tautan berikut: http://lms-sekolah.invalid/login",
        "expected": "Risiko Tinggi",
        "tips": "Perhatikan kata 'darurat', batas waktu '30 menit', dan permintaan 'kata sandi'."
    },
    {
        "id": "beasiswa_palsu",
        "title": "🎁 Penipuan Beasiswa",
        "category": "Ancaman Tinggi",
        "text": "Selamat! Anda terpilih sebagai penerima beasiswa prestasi dinas tahun ini. Kuota terbatas! Segera konfirmasi dan login dengan password email Anda di portal beasiswa-pendidikan.org dalam 2 jam.",
        "expected": "Risiko Tinggi",
        "tips": "Perhatikan desakan 'kuota terbatas' dan permintaan 'password' di luar domain resmi sekolah."
    },
    {
        "id": "resmi_sekolah",
        "title": "📢 Pengumuman Resmi Sekolah",
        "category": "Aman / Sah",
        "text": "Yth. Seluruh Siswa dan Guru SMAN 1, jadwal pelaksanaan Penilaian Akhir Semester (PAS) dapat dilihat melalui portal resmi sekolah di https://sman1.sch.id. Terima kasih atas perhatiannya.",
        "expected": "Aman / Sah",
        "tips": "Tidak ada permintaan kata sandi, tidak ada ancaman penutupan akun, dan menggunakan domain .sch.id."
    },
    {
        "id": "pesan_teman",
        "title": "💬 Pesan Teman Sekelas",
        "category": "Aman / Sah",
        "text": "Hai Andi, nanti pulang sekolah kita jadi kerja kelompok tugas literasi digital di perpustakaan jam 3 sore kan? Jangan lupa bawa buku catatannya ya.",
        "expected": "Aman / Sah",
        "tips": "Percakapan wajar sehari-hari tanpa tautan mencurigakan atau permintaan kredensial."
    }
]


def _generate_xai_explanation(score: float, phishing_signals: list, legitimate_signals: list) -> str:
    """Menghasilkan penjelasan Explainable AI (XAI) berbasis fitur kata kunci."""
    if score >= 70.0:
        if phishing_signals:
            cues_str = ", ".join(f"'{s}'" for s in phishing_signals[:4])
            return (f"Model mendeteksi probabilitas risiko tinggi ({score}%). "
                    f"Keputusan ini dipicu oleh keberadaan kata kunci berbobot ancaman: {cues_str}. "
                    "Kombinasi kata-kata ini memiliki korelasi kuat dengan indikator serangan phishing pada dataset pelatihan.")
        return f"Model mendeteksi pola probabilitas risiko tinggi ({score}%) berdasarkan struktur dan distribusi leksikal teks."
    elif score >= 40.0:
        if phishing_signals:
            cues_str = ", ".join(f"'{s}'" for s in phishing_signals[:3])
            return (f"Model mendeteksi kecurigaan tingkat sedang ({score}%). "
                    f"Terdapat beberapa kata yang mengarah ke risiko: {cues_str}, namun belum cukup untuk menyimpulkan ancaman fatal secara mutlak.")
        return f"Tingkat kecurigaan berada di kisaran sedang ({score}%). Diperlukan verifikasi tambahan terhadap domain dan identitas pengirim."
    else:
        if legitimate_signals:
            safe_str = ", ".join(f"'{s}'" for s in legitimate_signals[:3])
            return (f"Model menilai teks ini cenderung aman ({score}% risiko). "
                    f"Ditemukan indikator komunikasi resmi/wajar: {safe_str}, tanpa adanya kata desakan atau permintaan kredensial.")
        return (f"Model menilai teks ini cenderung aman ({score}% risiko). "
                "Tidak ditemukan pola kata kunci darurat, ancaman blokir, atau permintaan kredensial sensitif.")


def predict_phishing(text: str) -> dict:
    """Kontrak integrasi ML untuk deteksi teks phishing.

    Input: text (str) - teks subjek/pesan yang ingin diuji.
    Output: dict {
        "risk_score": float (0.0 - 100.0),
        "prediction_label": str ("High-Risk Phishing" | "Medium Risk" | "Legitimate / Safe"),
        "is_phishing": bool,
        "model_source": str ("trained_joblib" | "heuristic_fallback"),
        "disclaimer": str
    }
    """
    pipeline = load_pipeline()

    if pipeline is not None:
        try:
            # Model pipeline scikit-learn (TF-IDF + Logistic Regression)
            normalized = normalize_text(text)
            proba = pipeline.predict_proba([normalized])[0]
            classes = list(getattr(pipeline, "classes_", []))
            if not classes and hasattr(pipeline, "named_steps"):
                classes = list(getattr(pipeline.named_steps.get("classifier"), "classes_", []))
            phishing_index = classes.index(1) if 1 in classes else (1 if len(proba) > 1 else 0)
            phishing_proba = float(proba[phishing_index])
            score = round(phishing_proba * 100, 1)

            # Structural Calibration Layer: menangkap blind-spot TF-IDF pada phishing halus/typosquatting
            # serta mencegah false-positive pada pengingat tugas sekolah biasa tanpa URL/kredensial.
            raw_lower = clean_ocr_noise(text).lower()
            has_any_url = bool(re.search(r"https?://|www\.|\b(?:bit\.ly|tinyurl\.com|s\.id|cutt\.ly|rb\.gy)/\S+|\b[a-z0-9-]+\.(?:invalid|com|org|net|xyz|top|site|tk|freehost)(?:/|\b)", raw_lower))
            has_trusted_domain = bool(re.search(r"\.(?:sch\.id|ac\.id|go\.id)(?:/|\s|$|\)|,|;)", raw_lower))
            has_typosquat = bool(re.search(r"(?:sch|go|ac|lms|sekolah|sman\d*|pahoa)[-_](?:sch|id|go|login|verify|secure|portal|bantuan)\.(?:com|net|org|xyz|invalid|site)|(?:\.sch\.id\.)[a-z0-9-]+", raw_lower))
            has_shortener = bool(re.search(r"\b(?:bit\.ly|tinyurl\.com|s\.id|t\.co|cutt\.ly|rb\.gy)/\S+", raw_lower))
            has_suspicious_tld = bool(re.search(r"\.(?:invalid|xyz|top|tk|freehost|site|live|cc)(?:/|\s|$|\)|,|;)", raw_lower))
            has_cred_or_pin = bool(re.search(r"\b(?:password|kata sandi|sandi|pin|otp|login|kredensial|akun sekolah|akun admin|unlock\.exe)\b", raw_lower))
            has_qr_or_wifi_lure = bool(re.search(r"\b(?:scan ulang|stiker qr|qris|refund saldo|evil[\s-]?twin|captive portal|wifi tiruan|jaringan tiruan|dana kaget)\b", raw_lower))
            has_dangerous_attachment = bool(re.search(r"\b[\w.-]+\.(?:apk|exe|scr|bat|cmd|vbs|ps1)\b|\b(?:enable content|aktifkan makro|undangan_pernikahan|lihat_foto_paket)\b", raw_lower))

            structural_cues = []
            if has_dangerous_attachment:
                structural_cues.append("lampiran eksekusi berbahaya (.apk/.exe/makro)")
                score = max(score, 89.0)
            if has_typosquat:
                structural_cues.append("typosquatting domain sekolah")
                score = max(score, 84.0)
            if has_suspicious_tld and (has_cred_or_pin or has_qr_or_wifi_lure):
                structural_cues.append("domain tidak resmi + permintaan akses")
                score = max(score, 86.0)
            if has_shortener and (has_cred_or_pin or has_qr_or_wifi_lure):
                structural_cues.append("tautan shortener + permintaan login/PIN")
                score = max(score, 78.0)
            if has_qr_or_wifi_lure and has_cred_or_pin:
                structural_cues.append("umpan QR/Wi-Fi + permintaan PIN/login")
                score = max(score, 82.0)
            # Redam false positive: pesan pengingat sekolah biasa tanpa tautan/email/permintaan kredensial/QR/lampiran berbahaya
            if not has_any_url and not has_cred_or_pin and not has_qr_or_wifi_lure and not has_dangerous_attachment and "@" not in raw_lower:
                score = min(score, 32.0)
            # Redam false positive pada notifikasi resmi .sch.id/.go.id tanpa typosquatting/suspicious TLD
            if has_trusted_domain and not has_typosquat and not has_suspicious_tld and not has_shortener and not has_qr_or_wifi_lure and not has_dangerous_attachment:
                if "abaikan jika bukan anda" in raw_lower or "jadwal" in raw_lower or "pengumuman" in raw_lower or "tanpa perlu mengisi" in raw_lower:
                    score = min(score, 24.0)

            score = round(max(1.0, min(99.5, score)), 1)

            if score >= 70.0:
                label = "Risiko Tinggi (Phishing)"
                is_phishing = True
            elif score >= 40.0:
                label = "Kecurigaan Sedang"
                is_phishing = True
            else:
                label = "Cenderung Aman / Sah"
                is_phishing = False

            phishing_signals = list(structural_cues)
            legitimate_signals = []
            try:
                tfidf = pipeline.named_steps.get("tfidf")
                clf = pipeline.named_steps.get("classifier")
                if tfidf and clf and hasattr(clf, "coef_"):
                    vec = tfidf.transform([raw_lower])
                    nonzeros = vec.nonzero()[1]
                    fnames = tfidf.get_feature_names_out()
                    coefs = clf.coef_[0]
                    cues = [(fnames[i], float(vec[0, i] * coefs[i])) for i in nonzeros]
                    cues.sort(key=lambda x: x[1], reverse=True)

                    STOPWORDS = {
                        "untuk", "dan", "dari", "ini", "itu", "di", "ke", "pada", "dalam", "yang",
                        "dengan", "halo", "andi", "tak", "dikenal", "jangan", "balas", "pesan",
                        "no", "reply", "atau", "adalah", "saya", "kamu", "dia", "kami", "kita",
                        "mereka", "juga", "karena", "jika", "agar", "supaya", "bisa", "dapat",
                        "ada", "oleh", "baru", "bantuan", "tersebut", "urltoken", "numtoken",
                        "emailtoken", "http", "https", "com", "net", "org", "invalid", "sch", "id",
                        "raka", "budi", "nadia", "pak", "bu", "lain", "orang", "anda", "tidak",
                        "kepada", "melihat", "berikut", "sebagai", "saat", "akan", "telah",
                        # Kata netral aktivitas sekolah sehari-hari agar tidak tampil sebagai +ancaman palsu
                        "kerja", "digital", "jam", "sore", "pagi", "siang", "malam", "besok", "nanti",
                        "tugas", "buku", "catatan", "catatan ya", "kelompok", "kelas", "sekolah",
                        "siswa", "guru", "perpustakaan", "pulang", "jadi", "lupa", "bawa"
                    }

                    min_pos_weight = 0.02 if score >= 40.0 else 0.22
                    tfidf_phish = [
                        c[0] for c in cues
                        if c[1] > min_pos_weight and len(c[0]) > 2 and c[0].lower() not in STOPWORDS
                        and not any(sw in c[0].lower().split() for sw in ["dan", "untuk", "dari", "ke", "di", "ini", "jam", "kerja"])
                    ]
                    for sig in tfidf_phish:
                        if sig not in phishing_signals:
                            phishing_signals.append(sig)
                    phishing_signals = phishing_signals[:5]
                    legitimate_signals = [
                        c[0] for c in cues
                        if c[1] < 0 and len(c[0]) > 2 and c[0].lower() not in STOPWORDS
                    ][:3]
            except Exception:
                pass

            xai_exp = _generate_xai_explanation(score, phishing_signals, legitimate_signals)
            return {
                "risk_score": score,
                "prediction_label": label,
                "is_phishing": is_phishing,
                "model_source": "trained_joblib",
                "detected_signals": {
                    "phishing_signals": phishing_signals,
                    "legitimate_signals": legitimate_signals,
                },
                "xai_explanation": xai_exp,
                "disclaimer": "AI adalah alat bantu deteksi, bukan penentu mutlak atau kunci jawaban otomatis.",
            }
        except Exception as e:
            print(f"[ML Predictor] Error saat inferensi model: {e}")

    # Fallback Cerdas (saat model .joblib belum tersedia)
    # Menghitung heuristik kata kunci risiko agar integrasi UI tetap berjalan mulus
    text_lower = text.lower()
    suspicious_keywords = [
        "urgent", "segera", "otp", "password", "kata sandi", "verifikasi",
        "freehost", "diblokir", "hadiah", "transfer", "kuota terbatas"
    ]
    safe_keywords = [
        "kemdikbud.go.id", ".go.id", "tidak dipungut biaya", "resmi", "sosialisasi"
    ]

    matched_sus = [kw for kw in suspicious_keywords if kw in text_lower]
    matched_safe = [kw for kw in safe_keywords if kw in text_lower]

    sus_matches = len(matched_sus)
    safe_matches = len(matched_safe)

    if safe_matches > 0 and sus_matches == 0:
        score = 8.5
        label = "Cenderung Aman / Sah"
        is_phishing = False
    elif sus_matches >= 3:
        score = 94.2
        label = "Risiko Tinggi (Phishing)"
        is_phishing = True
    elif sus_matches >= 1:
        score = 68.4
        label = "Kecurigaan Sedang"
        is_phishing = True
    else:
        score = 15.0
        label = "Cenderung Aman / Sah"
        is_phishing = False

    xai_exp = _generate_xai_explanation(score, matched_sus, matched_safe)
    return {
        "risk_score": score,
        "prediction_label": label,
        "is_phishing": is_phishing,
        "model_source": "heuristic_fallback",
        "detected_signals": {
            "phishing_signals": matched_sus,
            "legitimate_signals": matched_safe,
        },
        "xai_explanation": xai_exp,
        "disclaimer": "AI adalah alat bantu deteksi, bukan penentu mutlak atau kunci jawaban otomatis.",
    }
