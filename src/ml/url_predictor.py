import re
import joblib
from pathlib import Path
from urllib.parse import urlparse

MODEL = Path(__file__).parents[2] / "models" / "url_pipeline.joblib"
_model = None

TRUSTED_ROOT_DOMAINS = (
    "docs.google.com",
    "drive.google.com",
    "classroom.google.com",
    "forms.gle",
    "kemdikbud.go.id",
    "belajar.id",
)
TRUSTED_ACADEMIC_TLDS = (".sch.id", ".ac.id", ".go.id")
SUSPICIOUS_TLDS = (
    ".invalid", ".xyz", ".top", ".tk", ".ml", ".ga", ".cf", ".gq",
    ".site", ".live", ".cc", ".click", ".work", ".freehost", ".pw",
)
URL_SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "s.id", "cutt.ly", "rb.gy", "ow.ly", "is.gd", "shorturl.at",
}
SUSPICIOUS_PATH_TERMS = (
    "login", "signin", "verify", "verifikasi", "password", "sandi", "pin",
    "refund", "unlock", "restore", "reset", "secure", "account", "claim", ".exe",
)
TYPOSQUAT_PATTERNS = (
    re.compile(r"(?:sch|go|ac|edu|lms|sekolah|pahoa|sman\d*)[-_](?:sch|id|go|ac|login|verify|secure|portal|bantuan)", re.I),
    re.compile(r"\.(?:sch|go|ac)\.id\.", re.I),  # subdomain spoofing e.g. sman1.sch.id.evil.com
)
IP_HOST_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


def _load_model():
    global _model
    if _model is None and MODEL.exists():
        try:
            _model = joblib.load(MODEL)
        except Exception:
            _model = None
    return _model


def _is_trusted_domain(host: str) -> bool:
    if not host:
        return False
    if host in TRUSTED_ROOT_DOMAINS or any(host.endswith("." + d) for d in TRUSTED_ROOT_DOMAINS):
        return True
    if any(host.endswith(tld) for tld in TRUSTED_ACADEMIC_TLDS):
        # Pastikan tidak ada spoofing subdomain seperti evil.sch.id.fake.com (sudah dicek lewat endswith)
        # dan tidak mengandung kata penipuan seperti freehost
        if not any(bad in host for bad in ("freehost", "verify-account", "login-urgent")):
            return True
    return False


def predict_url(url: str) -> dict:
    """Hybrid URL Phishing Detector: menggabungkan model joblib + fitur struktural domain Indonesia."""
    raw = str(url or "").strip()
    normalized = raw if re.match(r"^https?://", raw, re.I) else f"http://{raw}"
    parsed = urlparse(normalized.lower())
    host = (parsed.hostname or "").strip(".")
    path_query = f"{parsed.path or ''} {parsed.query or ''}".lower()

    model = _load_model()
    ml_score = None
    if model is not None:
        try:
            ml_score = float(model.predict_proba([raw.lower()])[0][1] * 100.0)
        except Exception:
            ml_score = None

    signals = []
    safe_signals = []
    structural_score = 30.0

    trusted = _is_trusted_domain(host)
    if trusted:
        safe_signals.append(f"domain_resmi ({host})")
        structural_score = 10.0
    else:
        if any(host.endswith(tld) for tld in SUSPICIOUS_TLDS):
            signals.append("ekstensi_domain_mencurigakan")
            structural_score = max(structural_score, 90.0)
        if any(rx.search(host) for rx in TYPOSQUAT_PATTERNS):
            signals.append("typosquatting_domain_sekolah")
            structural_score = max(structural_score, 92.0)
        if host in URL_SHORTENERS:
            signals.append("tautan_dipendekkan_shortener")
            structural_score = max(structural_score, 74.0)
        if IP_HOST_RE.match(host):
            signals.append("alamat_ip_langsung")
            structural_score = max(structural_score, 90.0)
        if "@" in (parsed.netloc or "") or "xn--" in host:
            signals.append("obfuskasi_url_atau_punycode")
            structural_score = max(structural_score, 88.0)
        if host.count("-") >= 2:
            signals.append("banyak_tanda_hubung_di_domain")
            structural_score = min(98.0, structural_score + 16.0)
        if parsed.scheme == "http":
            signals.append("tanpa_enkripsi_https")
            structural_score = min(98.0, structural_score + 8.0)
        if any(term in path_query for term in SUSPICIOUS_PATH_TERMS):
            signals.append("jalur_login_atau_verifikasi_eksternal")
            structural_score = min(98.0, structural_score + 18.0)

    # Kalibrasi akhir: hindari false positive ekstrem dari model char-ngram pada domain resmi (.sch.id / docs.google.com)
    if trusted and not signals:
        # Domain terpercaya: bobot struktural dominan, tetap beri sedikit ruang jika ada anomali path
        path_bump = 6.0 if ".exe" in path_query else 0.0
        final_score = min(22.0, structural_score + path_bump + ((ml_score or 0.0) * 0.05))
    elif signals:
        # Ada bukti struktural phishing kuat: gabungkan structural + ML
        final_score = max(structural_score, (structural_score * 0.72) + ((ml_score if ml_score is not None else structural_score) * 0.28))
    elif ml_score is not None:
        final_score = (ml_score * 0.55) + (structural_score * 0.45)
    else:
        final_score = structural_score

    final_score = round(max(1.0, min(99.5, final_score)), 1)
    if final_score >= 70.0:
        label = "Risiko Tinggi (URL Phishing)"
    elif final_score >= 40.0:
        label = "URL Perlu Verifikasi"
    else:
        label = "URL Cenderung Aman"

    return {
        "url": raw,
        "host": host,
        "risk_score": final_score,
        "prediction_label": label,
        "is_phishing": final_score >= 50.0,
        "url_signals": signals,
        "safe_signals": safe_signals,
        "raw_ml_score": round(ml_score, 1) if ml_score is not None else None,
        "model_source": "trained_url_hybrid" if model is not None else "url_structural_rules",
    }
