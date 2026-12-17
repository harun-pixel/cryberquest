"""
Multi-Format File, Email, Document, Attachment & Screenshot OCR Forensic Analyzer.

Mendukung analisis tanpa eksekusi (Safe Static Triage + Hybrid ML Ensemble):
1. Bukti Email (.eml) -> Header spoofing check (From vs Reply-To/Return-Path), subjek, isi, URL, lampiran.
2. Dokumen (.docx, .pdf, .html, .txt, .csv) -> Ekstraksi teks, URL tersembunyi, deteksi makro VBA / JavaScript PDF.
3. Gambar Screenshot (.png, .jpg, .jpeg, .webp) -> Metadata gambar (PIL) + OCR Noise Cleaning + Hybrid ML Ensemble.
4. Lampiran Mencurigakan (.apk, .exe, .scr, .bat, .zip, dll.) -> Audit ekstensi ganda, magic bytes (MZ/PK), isi ZIP/APK, SHA-256.
"""
import hashlib
import io
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from email import policy
from email.parser import BytesParser
try:
    from PIL import Image
except ImportError:
    Image = None

from src.ml.predictor import clean_ocr_noise
from src.ml.risk_engine import analyze_risk

DANGEROUS_EXTENSIONS = {
    ".apk", ".exe", ".scr", ".bat", ".cmd", ".vbs", ".js", ".jse", ".wsf",
    ".ps1", ".msi", ".com", ".pif", ".hta", ".jar", ".lnk", ".iso",
}
ARCHIVE_EXTENSIONS = {".zip", ".apk"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
DOUBLE_EXT_RE = re.compile(
    r"\.(?:pdf|doc|docx|xls|xlsx|ppt|pptx|jpg|jpeg|png|txt|mp4)\.(?:apk|exe|scr|bat|cmd|vbs|ps1|js|com)$",
    re.I,
)
EMAIL_ADDR_RE = re.compile(r"[\w.+-]+@([a-z0-9.-]+\.[a-z]{2,})", re.I)


def _extract_email_domain(header_val: str) -> str:
    m = EMAIL_ADDR_RE.search(str(header_val or ""))
    return m.group(1).lower() if m else ""


def _parse_eml_bytes(raw_bytes: bytes) -> dict:
    msg = BytesParser(policy=policy.default).parsebytes(raw_bytes)
    from_hdr = str(msg.get("From", ""))
    reply_to = str(msg.get("Reply-To", ""))
    return_path = str(msg.get("Return-Path", ""))
    subject = str(msg.get("Subject", ""))
    auth_res = str(msg.get("Authentication-Results", ""))

    from_dom = _extract_email_domain(from_hdr)
    reply_dom = _extract_email_domain(reply_to)
    ret_dom = _extract_email_domain(return_path)

    anomalies = []
    if from_dom and reply_dom and from_dom != reply_dom:
        anomalies.append(f"Header Spoofing: domain From ({from_dom}) berbeda dengan Reply-To ({reply_dom})")
    if from_dom and ret_dom and from_dom != ret_dom:
        anomalies.append(f"Return-Path Mismatch: domain From ({from_dom}) berbeda dengan Return-Path ({ret_dom})")
    if any(k in auth_res.lower() for k in ("spf=fail", "spf=softfail", "dkim=fail", "dmarc=fail")):
        anomalies.append("Otentikasi Email Gagal (SPF/DKIM/DMARC Fail)")

    body_parts = []
    attachments = []
    if msg.is_multipart():
        for part in msg.walk():
            fname = part.get_filename()
            if fname:
                attachments.append(fname)
                continue
            ctype = part.get_content_type()
            if ctype == "text/plain":
                try:
                    body_parts.append(part.get_content())
                except Exception:
                    pass
            elif ctype == "text/html" and not body_parts:
                try:
                    html_str = part.get_content()
                    links = re.findall(r'href=["\']([^"\']+)["\']', html_str, re.I)
                    stripped = re.sub(r"<[^>]+>", " ", html_str)
                    body_parts.append(stripped + (" " + " ".join(links) if links else ""))
                except Exception:
                    pass
    else:
        try:
            body_parts.append(msg.get_content())
        except Exception:
            body_parts.append(raw_bytes.decode("utf-8", errors="ignore"))

    for att in attachments:
        ext = os.path.splitext(att)[1].lower()
        if DOUBLE_EXT_RE.search(att) or ext in DANGEROUS_EXTENSIONS:
            anomalies.append(f"Lampiran email berbahaya terdeteksi: {att}")

    combined_text = (
        f"Pengirim: {from_hdr}\n"
        + (f"Reply-To: {reply_to}\n" if reply_to else "")
        + f"Subjek: {subject}\n\n"
        + "\n".join(str(p).strip() for p in body_parts if p)
        + (f"\n\nLampiran: {', '.join(attachments)}" if attachments else "")
    ).strip()

    return {
        "extracted_text": combined_text,
        "anomalies": anomalies,
        "meta": {
            "from": from_hdr,
            "reply_to": reply_to,
            "subject": subject,
            "attachments": attachments,
        },
    }


def _parse_docx_bytes(raw_bytes: bytes) -> dict:
    anomalies = []
    texts = []
    links = []
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        names = set(zf.namelist())
        if any("vbaproject.bin" in n.lower() for n in names):
            anomalies.append("Dokumen Word mengandung Makro VBA Aktif (vbaProject.bin) — risiko malware dokumen!")
        if "word/document.xml" in names:
            xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            for elem in root.iter():
                if elem.text and elem.text.strip():
                    texts.append(elem.text.strip())
        if "word/_rels/document.xml.rels" in names:
            rels_bytes = zf.read("word/_rels/document.xml.rels")
            r_root = ET.fromstring(rels_bytes)
            for elem in r_root.iter():
                target = elem.attrib.get("Target", "")
                if target.startswith(("http://", "https://")):
                    links.append(target)

    extracted = " ".join(texts)
    if links:
        extracted += "\n\nTautan di dalam dokumen: " + " ".join(sorted(set(links)))
    return {"extracted_text": extracted.strip(), "anomalies": anomalies, "links": links}


def _parse_pdf_bytes(raw_bytes: bytes) -> dict:
    anomalies = []
    raw_latin = raw_bytes.decode("latin-1", errors="ignore")
    for flag, desc in [
        ("/JavaScript", "PDF mengandung skrip /JavaScript tersembunyi"),
        ("/JS", "PDF mengandung objek eksekusi /JS"),
        ("/Launch", "PDF mengandung perintah /Launch (menjalankan program eksternal)"),
        ("/OpenAction", "PDF memiliki aksi otomatis (/OpenAction) saat dibuka"),
        ("/EmbeddedFiles", "PDF menyembunyikan file lampiran tertanam (/EmbeddedFiles)"),
    ]:
        if flag in raw_latin:
            anomalies.append(desc)

    uris = re.findall(r"/URI\s*\(([^)]+)\)", raw_latin)
    # Ekstrak teks literal di dalam tanda kurung PDF stream atau string ASCII yang terbaca
    paren_texts = re.findall(r"\(([A-Za-z0-9 ,.:;/!?@_\-\'\"https]{4,160})\)", raw_latin)
    ascii_blocks = re.findall(r"[A-Za-z0-9 ,.:;/!?@_\-]{12,}", raw_latin)
    filtered_blocks = [
        b.strip() for b in (paren_texts + ascii_blocks[:40])
        if not any(pdf_kw in b for pdf_kw in ("/Type", "/Font", "/Page", "endobj", "stream", "xref", "FlateDecode"))
    ]
    extracted = " ".join(filtered_blocks[:35])
    if uris:
        extracted += "\n\nTautan di dalam PDF: " + " ".join(sorted(set(uris)))
    return {"extracted_text": extracted.strip(), "anomalies": anomalies, "links": uris}


def analyze_uploaded_file(filename: str, raw_bytes: bytes, ocr_text: str = "") -> dict:
    """Analisis forensik terpadu untuk file bukti (Email, Dokumen, Gambar/OCR, atau Lampiran)."""
    fname = os.path.basename(str(filename or "bukti_upload.txt")).strip()
    ext = os.path.splitext(fname)[1].lower()
    size_kb = round(len(raw_bytes) / 1024.0, 1)
    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()

    file_anomalies = []
    file_category = "Dokumen / Teks"
    extracted_text = ""
    extra_meta = {}

    # 1. Cek Double Extension (misal: Tagihan.pdf.exe atau Undangan.jpg.apk)
    if DOUBLE_EXT_RE.search(fname):
        file_anomalies.append(f"Ekstensi Ganda Berbahaya ({fname}) — menyamar sebagai dokumen/gambar untuk menipu korban!")

    # 2. Cek Magic Bytes (Header Biner)
    is_pe_executable = raw_bytes[:2] == b"MZ"
    is_zip_container = raw_bytes[:4] == b"PK\x03\x04"
    is_pdf_header = raw_bytes[:4] == b"%PDF"

    if is_pe_executable and ext not in {".exe", ".dll", ".scr", ".com"}:
        file_anomalies.append(f"Pemalsuan Tipe File: '{fname}' berekstensi {ext} tetapi header binernya adalah program eksekusi Windows (MZ)!")

    # 3. Cabang Analisis Berdasarkan Jenis File
    if ext == ".eml":
        file_category = "Berkas Email (.eml)"
        parsed = _parse_eml_bytes(raw_bytes)
        extracted_text = parsed["extracted_text"]
        file_anomalies.extend(parsed["anomalies"])
        extra_meta = parsed["meta"]

    elif ext == ".docx" or (is_zip_container and ext == ".docx"):
        file_category = "Dokumen Word (.docx)"
        try:
            parsed = _parse_docx_bytes(raw_bytes)
            extracted_text = parsed["extracted_text"]
            file_anomalies.extend(parsed["anomalies"])
        except Exception:
            extracted_text = f"Berkas dokumen {fname}"

    elif ext == ".pdf" or is_pdf_header:
        file_category = "Dokumen PDF (.pdf)"
        parsed = _parse_pdf_bytes(raw_bytes)
        extracted_text = parsed["extracted_text"] or f"Dokumen PDF: {fname}"
        file_anomalies.extend(parsed["anomalies"])

    elif ext in IMAGE_EXTENSIONS:
        file_category = "Gambar / Screenshot Bukti"
        if Image is not None:
            try:
                with Image.open(io.BytesIO(raw_bytes)) as img:
                    extra_meta["dimensions"] = f"{img.width}×{img.height} px"
                    extra_meta["format"] = img.format
            except Exception:
                file_anomalies.append("File berekstensi gambar namun struktur gambar tidak valid/rusak.")
        cleaned_ocr = clean_ocr_noise(ocr_text)
        extracted_text = cleaned_ocr if cleaned_ocr else f"Screenshot bukti: {fname}"

    elif ext in ARCHIVE_EXTENSIONS or is_zip_container:
        file_category = "Paket Aplikasi Android (.apk)" if ext == ".apk" else "Arsip Terkompresi (.zip)"
        if ext == ".apk":
            file_anomalies.append("File instalasi aplikasi (.apk) di luar Play Store resmi — modus utama pencurian OTP/SMS perbankan!")
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                inner_files = zf.namelist()[:25]
                extra_meta["archive_files"] = inner_files
                if "AndroidManifest.xml" in inner_files or "classes.dex" in inner_files:
                    file_category = "Paket Aplikasi Android (.apk)"
                    file_anomalies.append("Berisi bytecode aplikasi Android (classes.dex / AndroidManifest.xml)")
                for inner in inner_files:
                    i_ext = os.path.splitext(inner)[1].lower()
                    if i_ext in DANGEROUS_EXTENSIONS or DOUBLE_EXT_RE.search(inner):
                        file_anomalies.append(f"Arsip menyimpan file eksekusi berbahaya di dalamnya: {inner}")
                extracted_text = f"Nama file: {fname}\nIsi arsip: {', '.join(inner_files[:12])}"
        except Exception:
            extracted_text = f"File lampiran arsip/aplikasi: {fname}"

    elif ext in DANGEROUS_EXTENSIONS or is_pe_executable:
        file_category = f"File Eksekusi / Skrip ({ext or 'binary'})"
        file_anomalies.append(f"File eksekusi langsung ({fname}) — JANGAN PERNAH dijalankan dari lampiran pesan/email!")
        extracted_text = f"Lampiran file eksekusi berbahaya: {fname}"

    else:
        # .txt, .html, .csv, .md, dll.
        file_category = f"Berkas Teks / Web ({ext or '.txt'})"
        raw_str = raw_bytes.decode("utf-8", errors="ignore")
        if ext in {".html", ".htm"}:
            links = re.findall(r'href=["\']([^"\']+)["\']', raw_str, re.I)
            forms = re.findall(r'<form[^>]*action=["\']([^"\']+)["\']', raw_str, re.I)
            if forms:
                file_anomalies.append(f"File HTML memiliki formulir pengiriman data eksternal ({forms[0]})")
            stripped = re.sub(r"<[^>]+>", " ", raw_str)
            extracted_text = clean_ocr_noise(stripped + (" " + " ".join(links) if links else ""))
        else:
            extracted_text = clean_ocr_noise(raw_str)

    # 4. Jalankan Hybrid ML Ensemble pada teks yang diekstrak + konteks nama file
    analysis_input = f"{fname}\n{extracted_text}".strip()
    ml_result = analyze_risk(analysis_input)

    # 5. Gabungkan anomali statis file (makro, double ext, .apk/.exe, spoofing header) ke skor akhir & sinyal XAI
    final_score = float(ml_result.get("risk_score", 0.0))
    if file_anomalies:
        anomaly_boost = min(96.0, 76.0 + len(file_anomalies) * 8.0)
        final_score = round(max(final_score, anomaly_boost), 1)

    if final_score >= 70.0:
        pred_label = "Risiko Tinggi (Phishing / File Berbahaya)"
        is_phishing = True
    elif final_score >= 40.0:
        pred_label = "Kecurigaan Sedang (Perlu Verifikasi)"
        is_phishing = True
    else:
        pred_label = "Cenderung Aman / Sah"
        is_phishing = False

    detected_signals = ml_result.get("detected_signals") or {"phishing_signals": [], "legitimate_signals": []}
    phish_sigs = list(detected_signals.get("phishing_signals", []))
    for anom in file_anomalies:
        short_anom = anom.split("—")[0].split(":")[0].strip()
        if short_anom not in phish_sigs:
            phish_sigs.insert(0, short_anom)

    xai_text = ml_result.get("xai_explanation", "")
    if file_anomalies:
        xai_text = f"[Audit Struktur File: {'; '.join(file_anomalies)}] " + xai_text

    return {
        "filename": fname,
        "file_category": file_category,
        "file_size_kb": size_kb,
        "sha256": sha256_hash[:16] + "..." + sha256_hash[-8:],
        "file_anomalies": file_anomalies,
        "extra_meta": extra_meta,
        "extracted_text": extracted_text[:4000],
        "risk_score": final_score,
        "prediction_label": pred_label,
        "is_phishing": is_phishing,
        "detected_signals": {
            "phishing_signals": phish_sigs[:6],
            "legitimate_signals": detected_signals.get("legitimate_signals", [])[:3],
        },
        "urls_found": ml_result.get("urls_found", []),
        "url_analysis": ml_result.get("url_analysis", []),
        "xai_explanation": xai_text.strip(),
        "model_source": "hybrid_file_and_ml_ensemble",
    }

