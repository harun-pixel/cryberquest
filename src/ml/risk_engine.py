"""Combine text ML, URL hybrid ML, and incident structural cues into one unified explainable risk engine."""
import re
from src.ml.predictor import predict_phishing
from src.ml.url_predictor import predict_url

URL_RE = re.compile(
    r"https?://[^\s<>\]\)\"']+|www\.[^\s<>\]\)\"']+|\b(?:bit\.ly|tinyurl\.com|s\.id|cutt\.ly)/[^\s<>\]\)\"']+|\b[a-z0-9][a-z0-9-]*\.(?:invalid|freehost|xyz|top|site|tk)(?:/[^\s<>\]\)\"']*)?",
    re.I,
)
EMAIL_DOMAIN_RE = re.compile(r"@([a-z0-9][a-z0-9.-]+\.[a-z]{2,})", re.I)

INCIDENT_SIGNAL_GROUPS = {
    "kredensial/PIN": ("password", "kata sandi", "sandi", "pin", "otp", "kredensial", "login admin"),
    "tautan/portal luar": ("portal", "tautan", "formulir", "captive", "cloud", "eksternal", "pihak ketiga"),
    "urgensi/ancaman": ("darurat", "segera", "dikunci", "diblokir", "hangus", "30 menit", "2 jam", "disebar"),
    "unduhan/QR/Wi-Fi": (".exe", "unduh", "stiker qr", "qris", "refund", "evil twin", "ssid", "wi-fi"),
}


def analyze_risk(text: str, *, selected_evidence=None):
    text = str(text or "")
    urls = URL_RE.findall(text)
    # Jika belum ada URL eksplisit tapi ada domain email, ikut analisis domain pengirim sebagai host
    for dom in EMAIL_DOMAIN_RE.findall(text):
        dom_url = f"http://{dom}"
        if not any(dom.lower() in u.lower() for u in urls):
            urls.append(dom_url)

    text_result = predict_phishing(text)
    url_results = [predict_url(u) for u in urls[:5]]
    url_score = max((item["risk_score"] for item in url_results), default=0.0)
    text_score = float(text_result.get("risk_score", 0.0))

    lower_text = text.lower()
    incident_cues = [
        label for label, terms in INCIDENT_SIGNAL_GROUPS.items()
        if any(t in lower_text for t in terms)
    ]

    if url_results:
        # Gabungkan Text ML + URL Hybrid ML secara seimbang; URL berisiko tinggi mendorong prioritas
        base_score = max(
            (text_score * 0.50) + (url_score * 0.50),
            url_score * 0.85 if url_score >= 75.0 else 0.0,
        )
    else:
        cue_boost = min(28.0, len(incident_cues) * 9.0)
        base_score = max(text_score, min(92.0, text_score * 0.65 + cue_boost + 18.0))

    evidence_count = len(selected_evidence or [])
    score = round(min(99.5, max(1.0, base_score + min(6.0, evidence_count * 1.5))), 1)

    if score >= 70.0:
        pred_label = "Risiko Tinggi (Phishing / Ancaman)"
        risk_label = "Risiko tinggi"
        is_phishing = True
    elif score >= 40.0:
        pred_label = "Kecurigaan Sedang (Perlu Verifikasi)"
        risk_label = "Perlu ditelusuri"
        is_phishing = True
    else:
        pred_label = "Cenderung Aman / Sah"
        risk_label = "Risiko rendah"
        is_phishing = False

    # Gabungkan sinyal XAI dari Text ML + URL ML + Incident Cues (unik, maksimal 6)
    merged_phishing = []
    for sig in (text_result.get("detected_signals") or {}).get("phishing_signals", []):
        if sig not in merged_phishing:
            merged_phishing.append(sig)
    for ur in url_results:
        for sig in ur.get("url_signals", []):
            pretty = sig.replace("_", " ")
            if pretty not in merged_phishing:
                merged_phishing.append(pretty)
    for cue in incident_cues:
        if cue not in merged_phishing:
            merged_phishing.append(cue)

    merged_safe = list((text_result.get("detected_signals") or {}).get("legitimate_signals", []))
    for ur in url_results:
        for sig in ur.get("safe_signals", []):
            if sig not in merged_safe:
                merged_safe.append(sig)

    xai_parts = [text_result.get("xai_explanation", "")]
    if url_results:
        top_u = max(url_results, key=lambda x: x["risk_score"])
        xai_parts.append(
            f"Analisis URL Hybrid pada '{top_u.get('host') or top_u.get('url')}' menilai risiko {top_u['risk_score']}% ({top_u['prediction_label']})."
        )

    return {
        "risk_score": score,
        "risk_label": risk_label,
        "prediction_label": pred_label,
        "is_phishing": is_phishing,
        "text_analysis": text_result,
        "url_analysis": url_results,
        "urls_found": urls,
        "evidence_count": evidence_count,
        "detected_signals": {
            "phishing_signals": merged_phishing[:6],
            "legitimate_signals": merged_safe[:3],
        },
        "xai_explanation": " ".join(p for p in xai_parts if p).strip(),
        "model_source": "ensemble_text_url_ml",
        "analysis_scope": "Hybrid Ensemble ML (Klasifikasi Teks TF-IDF + Analisis URL Struktural + Bukti Terpilih)",
        "disclaimer": "Skor ML membantu memprioritaskan pemeriksaan; keputusan akhir tetap berdasarkan bukti dan konteks kasus.",
    }
