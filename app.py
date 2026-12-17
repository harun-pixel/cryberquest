import os
import json
from pathlib import Path
from flask import Flask, render_template, session, request, jsonify, redirect, url_for, Response, abort
from functools import wraps
import hmac
import hashlib
import secrets
from datetime import timedelta
from src.game.engine import (
    get_all_missions,
    get_mission_by_id,
    calculate_score,
    determine_rank,
)
from src.game.witnesses import get_witness_config
from src.game.evaluation import (
    get_quiz_questions,
    grade_quiz,
    save_participant_record,
    calculate_evaluation_stats,
    generate_csv_export,
)
from src.ml.predictor import predict_phishing, clean_ocr_noise, AI_LAB_PRESETS
from src.ml.story_generator import story_generator
from src.ml.risk_engine import analyze_risk
from src.ml.file_analyzer import analyze_uploaded_file
from src.ml.adaptive_case_generator import generate_case_variant, validate_case_variant
from src.player.identity import get_or_create_player_id
from src.player.intelligence import get_player_intelligence_service
from src.ml.adaptive import get_adaptive_selector
from src.ml.adaptive_difficulty import recommend_difficulty
from src.ml.fuzzy_difficulty import calculate_fuzzy_difficulty
from src.player.span_matcher import SpanSelectionError, match_selections, validate_selection
from src.player.database import log_player_telemetry, get_player_telemetry, get_player_telemetry_summary
from src.game.leaderboard import (
    create_room, get_room, join_room, update_room_participant_score,
    get_room_leaderboard, update_solo_leaderboard, get_solo_leaderboard,
    get_all_active_rooms, clear_solo_leaderboard
)

app = Flask(__name__)

# Cache ringan server-side untuk varian kasus adaptif agar cookie session browser tetap kecil (<4KB)
_ADAPTIVE_VARIANT_CACHE = {}


def _get_cached_adaptive_variant():
    pid = session.get("player_id")
    if pid and pid in _ADAPTIVE_VARIANT_CACHE:
        return _ADAPTIVE_VARIANT_CACHE[pid]
    return session.get("active_adaptive_case")


def _set_cached_adaptive_variant(variant):
    pid = get_or_create_player_id(session)
    _ADAPTIVE_VARIANT_CACHE[pid] = variant
    session.pop("active_adaptive_case", None)


def _clear_cached_adaptive_variant():
    pid = session.get("player_id")
    if pid:
        _ADAPTIVE_VARIANT_CACHE.pop(pid, None)
    session.pop("active_adaptive_case", None)


@app.after_request
def inject_mobile_landscape_enforcer(response):
    """Sisipkan script wajib-landscape & tampilan desktop 1:1 secara otomatis pada semua halaman HTML mobile."""
    if (
        response.status_code == 200
        and response.mimetype == "text/html"
        and not response.direct_passthrough
    ):
        html = response.get_data(as_text=True)
        tag = '<script src="/static/js/mobile_landscape_lock.js?v=6"></script>'
        if "mobile_landscape_lock.js" not in html:
            if "</head>" in html:
                html = html.replace("</head>", f"    {tag}\n</head>", 1)
                response.set_data(html)
            elif "</body>" in html:
                html = html.replace("</body>", f"    {tag}\n</body>", 1)
                response.set_data(html)
    return response

# Pemetaan 1-to-1 antara kunci ruangan di Peta Kampus dan ID Kasus Investigasi
ROOM_KEY_TO_CASE_ID = {
    "classroom": "Q01",
    "computer_lab": "Q02",
    "science_lab": "Q03",
    "library": "Q04",
    "administration": "Q05",
    "principal_office": "Q05",
    "counseling": "Q06",
    "sickbay": "Q07",
    "parking": "Q08",
    "mosque": "Q09",
    "canteen": "Q10",
    "multipurpose": "Q11",
}
CASE_ID_TO_ROOM_KEY = {
    "Q01": "classroom",
    "Q02": "computer_lab",
    "Q03": "science_lab",
    "Q04": "library",
    "Q05": "administration",
    "Q06": "counseling",
    "Q07": "sickbay",
    "Q08": "parking",
    "Q09": "mosque",
    "Q10": "canteen",
    "Q11": "multipurpose",
}

# Configuration & Security Settings
DEFAULT_DEV_SECRET = "cyberquest-secret-key-development-2026"
app.secret_key = os.environ.get("FLASK_SECRET_KEY", DEFAULT_DEV_SECRET)

# Strict check: Block application if in production mode without explicit secret key
if os.environ.get("CYBERQUEST_ENV") == "production" and app.secret_key == DEFAULT_DEV_SECRET:
    raise RuntimeError("CRITICAL SECURITY ERROR: FLASK_SECRET_KEY wajib diatur dengan nilai rahasia acak kuat ketika CYBERQUEST_ENV='production'.")

# Session Security Configuration for LAN
app.config.update(
    PERMANENT_SESSION_LIFETIME=timedelta(hours=2),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

# In local dev/LAN, use environment variable or fallback to default
DEFAULT_DEV_PASSKEY = "cyberquest-fasilitator-2026"
FACILITATOR_PASSKEY = os.environ.get("FACILITATOR_PASSKEY", DEFAULT_DEV_PASSKEY)

# Separate API token for programmatic access (different from facilitator web passkey)
FACILITATOR_API_TOKEN = os.environ.get("FACILITATOR_API_TOKEN", "cyberquest-api-token-2026")


def generate_csrf_token():
    """Generate or retrieve a CSRF token tied to the current session."""
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(24)
    return session["_csrf_token"]


app.jinja_env.globals["csrf_token"] = generate_csrf_token


def validate_csrf():
    """Verify that incoming POST form includes matching CSRF token."""
    token = request.form.get("csrf_token")
    expected = session.get("_csrf_token")
    if not token or not expected or not hmac.compare_digest(token, expected):
        abort(400, description="CSRF validation failed: Token tidak valid atau kedaluwarsa.")


def require_facilitator_auth(f):
    """Decorator to protect facilitator routes strictly via session or separated Bearer API token."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # 1. Enforce rejection of default passkey if deployed in non-local production
        if os.environ.get("CYBERQUEST_ENV") == "production" and FACILITATOR_PASSKEY == DEFAULT_DEV_PASSKEY:
            if request.path.startswith("/api/facilitator"):
                return jsonify({"error": "Security Alert: FACILITATOR_PASSKEY default tidak boleh digunakan di lingkungan jaringan produksi."}), 500
            abort(500, description="FACILITATOR_PASSKEY default tidak aman.")

        # 2. Check if facilitator is logged in via authenticated session
        if session.get("is_facilitator"):
            session.permanent = True
            return f(*args, **kwargs)
        
        # 3. Check for Bearer token in Authorization header (programmatic API token only)
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
            # Constant-time comparison using distinct API token
            if hmac.compare_digest(token, FACILITATOR_API_TOKEN):
                return f(*args, **kwargs)
            
        # If API request without valid auth, return JSON 401
        if request.path.startswith("/api/facilitator"):
            return jsonify({"error": "Unauthorized. Akses fasilitator memerlukan otentikasi login yang sah."}), 401
            
        # For HTML view, redirect to facilitator login page
        return redirect(url_for("facilitator_login"))
    return decorated_function


@app.route("/")
def dashboard():
    session.setdefault("score", 0)
    session.setdefault("completed", [])
    session.setdefault("case_scores", {})

    missions = get_all_missions()

    return render_template(
        "dashboard.html",
        score=session["score"],
        completed=len(session["completed"]),
        total_missions=max(10, len(missions)),
        rank=determine_rank(session["score"]),
        missions=missions,
        player_name=session.get("student_name", ""),
        student_class=session.get("student_class", ""),
        active_case_id=session.get("active_case_id"),
        active_room_code=session.get("active_room_code"),
        need_profile=(request.args.get("need_profile") == "1"),
        pre_test_done="pre_test_percent" in session,
        pre_test_score=session.get("pre_test_percent", 0),
        post_test_done="post_test_percent" in session,
        feedback_done="feedback_submitted" in session,
    )


@app.route("/solo/start", methods=["POST"])
def start_solo_profile():
    """Mulai sesi Solo baru: wajib input nama untuk profiling & bersihkan sisa leaderboard solo lama."""
    raw_name = (request.form.get("player_name") or "").strip()
    raw_class = (request.form.get("student_class") or "").strip()
    if not raw_name:
        return redirect(url_for("dashboard", need_profile=1))

    # Bersihkan sisa data leaderboard solo lama agar selalu bersih untuk user baru
    try:
        clear_solo_leaderboard()
    except Exception as _e:
        print(f"[Leaderboard] Gagal membersihkan solo leaderboard: {_e}")

    # Reset seluruh progres sesi untuk profil user baru
    session["player_id"] = f"solo_{secrets.token_hex(8)}"
    session["student_name"] = raw_name[:60]
    session["student_class"] = raw_class[:40]
    session["play_mode"] = "solo"
    session["score"] = 0
    session["completed"] = []
    session["case_scores"] = {}
    session.pop("active_case_id", None)
    session.pop("active_room_code", None)
    _clear_cached_adaptive_variant()
    session.pop("last_result", None)
    session.pop("fuzzy_difficulty", None)

    return redirect(url_for("school_map"))


@app.route("/school-map")
def school_map():
    session.setdefault("score", 0)
    session.setdefault("completed", [])
    session.setdefault("case_scores", {})

    completed_ids = set(session.get("completed", []))

    # Wajib input nama profiling sebelum main Solo
    if not session.get("student_name") and not session.get("active_room_code"):
        return redirect(url_for("dashboard", need_profile=1))

    # Kunci konsentrasi: jika sedang mengerjakan tugas kasus yang belum selesai, wajib tuntaskan dulu
    active_case_id = session.get("active_case_id")
    if active_case_id and active_case_id not in completed_ids:
        return redirect(url_for("investigation", case_id=active_case_id, locked=1))

    missions = get_all_missions()

    # Tambahkan status dinamis ke setiap misi
    for m in missions:
        m["is_completed"] = m["case_id"] in completed_ids

    # Hitung status kelulusan tiap ruangan
    is_lab_done = all(m["is_completed"] for m in missions if m["location"] == "computer_lab")
    is_teachers_done = all(m["is_completed"] for m in missions if m["location"] == "teachers_room")
    is_library_done = all(m["is_completed"] for m in missions if m["location"] == "library")
    is_principal_done = all(m["is_completed"] for m in missions if m["location"] == "principal_office")
    is_yard_done = all(m["is_completed"] for m in missions if m["location"] == "school_yard")

    # Hitung rekomendasi ruangan adaptif berikutnya dari BKT untuk disorot di peta
    player_id = get_or_create_player_id(session)
    rec = get_adaptive_selector().select_next_case(player_id)
    rec_case_id = rec.get("case_id")
    if rec_case_id in completed_ids:
        rec_case_id = next((m["case_id"] for m in missions if m["case_id"] not in completed_ids), None)
    recommended_room = CASE_ID_TO_ROOM_KEY.get(rec_case_id) if rec_case_id else None
    recommended_reason = rec.get("reason", "") if rec_case_id else ""

    return render_template(
        "school_map.html",
        score=session["score"],
        completed_count=len(completed_ids),
        total_missions=max(10, len(missions)),
        missions=missions,
        is_lab_done=is_lab_done,
        is_teachers_done=is_teachers_done,
        is_library_done=is_library_done,
        is_principal_done=is_principal_done,
        is_yard_done=is_yard_done,
        active_room_code=session.get("active_room_code"),
        player_name=session.get("student_name") or "Detektif Siber",
        student_class=session.get("student_class", ""),
        play_mode="multiplayer" if session.get("active_room_code") else "solo",
        recommended_case_id=rec_case_id,
        recommended_room=recommended_room,
        recommended_reason=recommended_reason,
    )


@app.route("/investigation")
@app.route("/investigation/<case_id>")
def investigation(case_id=None):
    session.setdefault("score", 0)
    session.setdefault("completed", [])
    session.setdefault("case_scores", {})

    missions = get_all_missions()
    if not missions:
        return "Belum ada misi yang terdaftar dalam database kasus.", 404

    completed_ids = set(session.get("completed", []))

    # Kunci konsentrasi: jika masih ada kasus aktif yang belum diselesaikan, paksa kembali ke kasus tersebut
    active_case_id = session.get("active_case_id")
    if active_case_id and active_case_id not in completed_ids and case_id != active_case_id:
        return redirect(url_for("investigation", case_id=active_case_id, locked=1))

    # Tutup kasus yang sudah selesai agar user fokus ke kasus berikutnya
    if case_id and case_id in completed_ids:
        return redirect(url_for("school_map", closed=case_id))

    # Cari misi yang sesuai atau ambil misi pertama yang belum selesai
    case = None
    if case_id:
        case = get_mission_by_id(case_id)
    
    if not case:
        for m in missions:
            if m["case_id"] not in completed_ids:
                case = m
                break
        if not case:
            return redirect(url_for("school_map", all_done=1))

    adaptive_variant = _get_cached_adaptive_variant()
    resolved_base_id = case.get("base_case_id") or case.get("case_id")
    if adaptive_variant and adaptive_variant.get("base_case_id") == resolved_base_id:
        case = adaptive_variant
    else:
        # Otomatis terapkan adaptasi Fuzzy & acak opsi bahkan jika user masuk langsung ke URL kasus
        profiles = session.get("fuzzy_difficulty", {})
        cur_fuzzy = float(profiles.get("_overall", 35.0))
        auto_variant = generate_case_variant(case, cur_fuzzy)
        if validate_case_variant(auto_variant).get("valid"):
            _set_cached_adaptive_variant(auto_variant)
            case = auto_variant

    resolved_case_id = case.get("base_case_id") or case.get("case_id")
    # Tandai kasus ini sebagai tugas aktif agar user harus menyelesaikannya dulu sebelum melihat peta
    session["active_case_id"] = resolved_case_id

    witness = get_witness_config(resolved_case_id)

    return render_template(
        "investigation.html",
        case=case,
        witness=witness,
        score=session["score"],
        completed_count=len(session["completed"]),
        total_missions=max(10, len(missions)),
        player_name=session.get("student_name") or "Tim Keamanan Digital",
        focus_locked=(request.args.get("locked") == "1"),
    )


@app.route("/ai-lab")
def ai_lab():
    """Halaman Terminal Riset & Eksplorasi AI (Lab Komputer Sandbox)."""
    session.setdefault("score", 0)
    session.setdefault("completed", [])
    return render_template(
        "ai_lab.html",
        presets=AI_LAB_PRESETS,
        score=session.get("score", 0),
        completed_count=len(session.get("completed", [])),
        student_name=session.get("student_name", "Detektif Siber"),
    )


@app.route("/api/predict", methods=["POST"])
def api_predict():
    """Endpoint untuk asisten AI - Menjalankan Hybrid Ensemble ML (Teks TF-IDF + URL Hybrid + OCR Cleaner)."""
    data = request.get_json() or {}
    text = clean_ocr_noise(data.get("text", ""))
    if not text:
        return jsonify({"error": "Teks untuk inferensi tidak boleh kosong"}), 400

    result = analyze_risk(text)
    return jsonify(result)


@app.route("/api/ai-lab/upload-analyze", methods=["POST"])
def api_ai_lab_upload_analyze():
    """Analisis file bukti yang di-upload di AI Lab (.eml, .docx, .pdf, .txt, .apk, .exe, .zip, atau gambar screenshot)."""
    uploaded = request.files.get("file")
    ocr_text = (request.form.get("ocr_text") or "").strip()
    if not uploaded or not uploaded.filename:
        return jsonify({"error": "Silakan pilih file bukti terlebih dahulu."}), 400

    raw_bytes = uploaded.read(10 * 1024 * 1024 + 1)
    if len(raw_bytes) > 10 * 1024 * 1024:
        return jsonify({"error": "Ukuran file maksimal adalah 10 MB."}), 413

    result = analyze_uploaded_file(uploaded.filename, raw_bytes, ocr_text=ocr_text)
    return jsonify(result)


@app.route("/api/risk/analyze", methods=["POST"])
def api_risk_analyze():
    """Analyze message text and any embedded URLs with the ensemble engine."""
    data = request.get_json() or {}
    text = data.get("text", "")
    if not text:
        return jsonify({"error": "Teks untuk analisis tidak boleh kosong"}), 400
    return jsonify(analyze_risk(text, selected_evidence=data.get("selected_evidence", [])))


def _resolve_mission_case(case_id):
    """Resolve either a canonical case ID (e.g. Q01) or an adaptive variant ID (e.g. Q01-V67be43)."""
    if not case_id:
        return None, None
    raw_id = str(case_id).strip()
    base_id = raw_id.split("-V")[0] if "-V" in raw_id else raw_id
    base_case = get_mission_by_id(base_id)
    adaptive_variant = _get_cached_adaptive_variant()
    if adaptive_variant and adaptive_variant.get("case_id") == raw_id and base_case:
        merged = dict(base_case)
        merged.update(adaptive_variant)
        # Keep full valid evidence_options on base_case fallback so pinned E1/E3 never fail validation
        merged["_all_evidence_options"] = base_case.get("evidence_options", [])
        return merged, base_id
    if base_case:
        merged = dict(base_case)
        merged["_all_evidence_options"] = base_case.get("evidence_options", [])
        return merged, base_id
    return None, None


@app.route("/api/investigation/analyze", methods=["POST"])
def api_investigation_analyze():
    """Analyze the current case artifact together with evidence selected so far."""
    data = request.get_json() or {}
    case, canonical_id = _resolve_mission_case(data.get("case_id"))
    if not case:
        return jsonify({"error": "Kasus tidak ditemukan"}), 404

    all_ev_opts = case.get("_all_evidence_options") or case.get("evidence_options", [])
    selected_ids = set(data.get("selected_evidence", []))
    valid_ids = {item.get("id") for item in all_ev_opts}
    invalid_ids = sorted(selected_ids - valid_ids)
    if invalid_ids:
        return jsonify({"error": f"ID bukti tidak valid: {', '.join(invalid_ids)}"}), 400
    evidence = [item for item in all_ev_opts if item.get("id") in selected_ids]
    artifact = case.get("model_input") or case.get("message", "")
    sender_ctx = case.get("sender_email") or case.get("sender") or ""
    full_artifact = f"{sender_ctx} {artifact} {case.get('message', '')}".strip()
    # Gunakan Hybrid Ensemble ML (Text TF-IDF + URL Hybrid + Sinyal Insiden) secara konsisten di seluruh 11 kasus
    result = analyze_risk(full_artifact, selected_evidence=evidence)

    selected_labels = {item["id"]: item["label"] for item in evidence}
    q04_facts = {
        "E1": "Domain pengirim berbeda dari kanal resmi perpustakaan.",
        "E2": "Pesan meminta memasukkan akun administrator ke formulir eksternal.",
        "E3": "Tautan sinkronisasi berada pada sumber yang tidak terverifikasi.",
        "E5": "Pesan mengancam data anggota akan dikunci dan mendorong tindakan segera.",
    }
    result["facts_found"] = [q04_facts[eid] for eid in selected_ids if eid in q04_facts] if case.get("case_id") == "Q04" else []
    if case.get("case_id") == "Q04" and "E4" in selected_ids:
        result["unsupported_claims"] = ["E4 dipilih, tetapi Q04 tidak menyediakan log akses, perangkat asing, atau metadata teknis yang mendukung anomali teknis."]
    else:
        result["unsupported_claims"] = []
    result["evidence_review"] = [
        {"id": item["id"], "label": item["label"], "assessment": "Dipilih pemain dan dianalisis"}
        for item in evidence
    ]
    result["unchecked_evidence"] = [
        {"id": item["id"], "label": item["label"]}
        for item in case.get("evidence_options", []) if item["id"] not in selected_labels
    ]
    result["risk_summary"] = "Kredensial admin dapat dicuri dan akses database anggota dapat disalahgunakan." if case.get("case_id") == "Q04" else "Risiko perlu dikonfirmasi melalui artefak dan log yang relevan."
    result["safe_recommendation"] = "Jangan membalas atau membuka tautan; simpan email, hubungi IT melalui kontak resmi, cabut sesi asing, dan batasi akses database."
    result["next_step"] = (
        "Periksa bukti lain yang dapat mengonfirmasi kronologi dan sumber akses."
        if len(evidence) < 2 else
        "Bandingkan kronologi dan sumber bukti; pastikan ada konfirmasi sebelum mengambil tindakan."
    )
    result["confidence_note"] = "Keyakinan bertambah jika beberapa bukti independen saling menguatkan."
    return jsonify(result)


@app.route("/api/conversation/generate", methods=["POST"])
def api_conversation_generate():
    """Create a varied, case-grounded conversation for the room overlay.

    This is deliberately grounded in the authored mission data: the existing
    phishing classifier scores text but is not a generative language model.
    Variations make replay less predictable without allowing the story to drift
    away from the selected case or its evidence.
    """
    data = request.get_json() or {}
    case, case_id = _resolve_mission_case(data.get("case_id"))
    if not case:
        return jsonify({"error": "Kasus tidak ditemukan"}), 404

    character = case.get("character") or {}
    evidence = case.get("evidence_options") or []
    generated = story_generator.generate(
        case_id=case_id,
        title=case.get("title") or "Kasus investigasi",
        room=case.get("location") or "generic",
        name=character.get("name") or "Teman",
        role=character.get("role") or "saksi",
        dialogue=character.get("dialogue") or case.get("message") or "Ada sesuatu yang perlu kita cek bersama.",
        focus=(evidence[0].get("label") if evidence else "catatan aktivitas ruangan"),
    )
    return jsonify(generated)

    character = case.get("character") or {}
    name = character.get("name") or "Teman"
    role = character.get("role") or "Saksi"
    room = case.get("location_name") or case.get("location") or "ruangan ini"
    title = case.get("title") or "Kasus investigasi"
    dialogue = character.get("dialogue") or case.get("message") or "Aku menemukan sesuatu yang perlu kita cek bersama."
    evidence = case.get("evidence_options") or []
    labels = [item.get("label") for item in evidence if item.get("label")]
    focus = labels[0] if labels else "catatan aktivitas ruangan"
    second_focus = labels[1] if len(labels) > 1 else "log akses dan kronologi kejadian"

    opening = [
        f"Hai, {name}! Aku baru sampai di {room.lower()}. Kamu kelihatan sedang memikirkan sesuatu—ada yang bisa kubantu?",
        f"Halo, {name}. Sebelum kita mulai di {room.lower()}, ceritakan dulu apa yang membuatmu khawatir.",
        f"Hei, {name}! Aku lihat kamu memeriksa area ini. Kita telusuri bersama supaya tidak ada petunjuk yang terlewat, ya."
    ]
    probing = [
        f"Berarti fokus pertama kita {focus.lower()}. Menurutmu, kapan perubahan itu mulai terlihat?",
        f"Kalau begitu kita cocokkan {focus.lower()} dengan {second_focus.lower()}. Ada waktu atau perangkat yang terasa janggal?",
        f"Jangan langsung menyimpulkan. Kita amankan dulu {focus.lower()}, lalu bandingkan dengan bukti lain. Setuju?"
    ]
    closing = [
        f"Setuju. Kita catat kronologinya, simpan buktinya, lalu buka kasus {case_id} — {title} untuk pemeriksaan terarah.",
        f"Oke, kita bekerja berdua: verifikasi bukti di {room.lower()} dan jangan menyebarkan data sebelum sumbernya jelas.",
        f"Sip. Petunjuknya sudah mengarah ke kasus {case_id}. Ayo mulai investigasi dan uji setiap temuan, bukan menebak."
    ]
    witness_opening = [
        f"Aku masih kepikiran ini. {dialogue}",
        f"Begini ceritanya: {dialogue}",
        f"Aku menemukan kejanggalan. {dialogue}",
    ]
    witness_followup = [
        f"Sebagai {role.lower()}, aku ingat urutannya seperti ini: {dialogue}",
        f"Yang paling membuatku khawatir adalah bagian ini: {dialogue}",
        f"Aku belum berani menyimpulkan, tetapi catatanku berbunyi: {dialogue}",
    ]
    turns = [
        {"speaker": "Andi", "avatar": "🧑🏻‍🎓", "line": secrets.choice(opening)},
        {"speaker": name, "avatar": "🧑🏻", "line": secrets.choice(witness_opening)},
        {"speaker": "Andi", "avatar": "🧑🏻‍🎓", "line": secrets.choice(probing)},
        {"speaker": name, "avatar": "🧑🏻", "line": secrets.choice(witness_followup)},
        {"speaker": "Andi", "avatar": "🧑🏻‍🎓", "line": secrets.choice(closing)},
    ]
    return jsonify({
        "case_id": case_id,
        "case_title": title,
        "room": room,
        "turns": turns,
        "story_version": secrets.token_hex(4),
        "generator": "case-grounded-variation",
    })


@app.route("/api/phrase-investigation/evaluate", methods=["POST"])
def api_phrase_investigation_evaluate():
    """Evaluate pilot text spans server-side without changing official scoring."""
    data = request.get_json() or {}
    raw_case_id = data.get("case_id")
    case_id = str(raw_case_id).split("-V")[0] if raw_case_id and "-V" in str(raw_case_id) else raw_case_id
    # Izinkan seluruh kasus Q01-Q11 yang terdaftar
    valid_cases = {f"Q{i:02d}" for i in range(1, 12)}
    if case_id not in valid_cases:
        return jsonify({"error": f"Investigasi teks interaktif tidak tersedia untuk kasus {raw_case_id}"}), 400
    case = get_mission_by_id(case_id)
    if not case:
        return jsonify({"error": "Kasus tidak ditemukan"}), 404
    annotation_path = Path(__file__).parent / "data" / "cases" / "phrase_annotations.json"
    entries = json.loads(annotation_path.read_text(encoding="utf-8"))
    entry = next((item for item in entries if item.get("case_id") == case_id), None)
    if not entry:
        return jsonify({"error": "Anotasi kasus tidak tersedia"}), 503
    universe_path = Path(__file__).parent / "data" / "cases" / "phrase_pilot_universes.json"
    universes = json.loads(universe_path.read_text(encoding="utf-8"))
    universe = next((item for item in universes if item.get("case_id") == case_id), None)
    if not universe:
        return jsonify({"error": "Phrase-pilot answer universe tidak tersedia"}), 503
    annotations_by_id = {item["phrase_id"]: item for item in entry.get("annotations", [])}
    case_evidence_ids = {item.get("id") for item in case.get("evidence_options", [])}
    required = set(universe.get("required_evidence_ids", []))
    review_required = set(universe.get("review_required_evidence_ids", []))
    distractor_phrase_ids = set(universe.get("distractor_phrase_ids", []))
    mapped_evidence_ids = {
        evidence_id for annotation in annotations_by_id.values()
        for evidence_id in annotation.get("evidence_ids", [])
    }
    if ((required | review_required) - case_evidence_ids
            or required - mapped_evidence_ids
            or review_required - mapped_evidence_ids
            or any(pid not in annotations_by_id for pid in distractor_phrase_ids)):
        return jsonify({"error": "Phrase-pilot answer universe tidak valid"}), 503
    required_phrase_ids = {
        pid for pid, annotation in annotations_by_id.items()
        if set(annotation.get("evidence_ids", [])) & required and annotation.get("adjudication_status") == "REQUIRED"
    }
    review_phrase_ids = {
        pid for pid, annotation in annotations_by_id.items()
        if set(annotation.get("evidence_ids", [])) & review_required and annotation.get("adjudication_status") == "REVIEW_REQUIRED"
    }
    fields = {name: case.get(name, "") for name in ("sender", "subject", "message")}
    try:
        selections = [validate_selection(item, case_id=case_id, source_text=fields.get(item.get("artifact_field"), "")) for item in data.get("selections", [])]
        matches, matched, false_positive_ids = match_selections(selections, entry.get("annotations", []), source_fields=fields)
    except (SpanSelectionError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400
    distractors = distractor_phrase_ids
    review_selected = {match.phrase_id for match in matches if match.status == "review_required"}
    review_selected &= review_phrase_ids
    selected_distractors = {match.phrase_id for match in matches if match.status == "false_positive" and match.phrase_id in distractors}
    tp = len(matched & required_phrase_ids)
    fp = len(false_positive_ids)
    fn = len(required_phrase_ids - matched)
    tn = len(distractors - selected_distractors) if distractors else None
    ratio = lambda n, d: round(n / d, 4) if d else None
    return jsonify({
        "case_id": case_id, "submitted": True, "status": "available" if tn is not None else "partial_no_tn",
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": ratio(tp, tp + fp), "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn), "specificity": ratio(tn, tn + fp) if tn is not None else None,
        "review_required_selected": sorted(review_selected),
        "review_required_not_selected": sorted(review_phrase_ids - review_selected),
        "matches": [match.__dict__ for match in matches],
    })


@app.route("/api/investigation/verify-oob", methods=["POST"])
def api_investigation_verify_oob():
    """Return the scripted Q04 independent-channel verification event."""
    data = request.get_json() or {}
    if data.get("case_id") != "Q04":
        return jsonify({"error": "Verifikasi kanal terpisah hanya tersedia untuk Q04"}), 400
    event = {
        "status": "verified_independent_channel",
        "source": "kontak internal Koordinator IT yang sudah dikenal dalam skenario",
        "message": "Koordinator IT mengonfirmasi bahwa library-secure.invalid bukan kanal resmi dan tidak ada permintaan akun administrator.",
        "is_game_simulation": True,
    }
    session["q04_oob_verification"] = event
    return jsonify(event)


@app.route("/api/submit-decision", methods=["POST"])
def api_submit_decision():
    """Endpoint untuk mengevaluasi keputusan investigasi pemain."""
    session.setdefault("score", 0)
    session.setdefault("completed", [])
    session.setdefault("case_scores", {})

    # Get or create player ID (server-side, secure)
    player_id = get_or_create_player_id(session)
    pi_service = get_player_intelligence_service()

    data = request.get_json() or {}
    raw_case_id = data.get("case_id")
    selected_evidence = data.get("selected_evidence", [])
    selected_action = data.get("selected_action")
    reasoning = data.get("reasoning", "")
    branch_answer = data.get("branch_answer")
    phrase_selections = data.get("phrase_selections", [])
    elapsed_seconds = max(0, min(3600, int(data.get("elapsed_seconds", 0) or 0)))
    adaptive_case_id = data.get("adaptive_case_id") or (str(raw_case_id) if raw_case_id and "-V" in str(raw_case_id) else None)

    case, case_id = _resolve_mission_case(raw_case_id)
    if not case:
        return jsonify({"error": f"Kasus {raw_case_id} tidak ditemukan"}), 404

    # Backend authoritative validation: pastikan action valid
    valid_action_ids = [opt["id"] for opt in case.get("action_options", [])]
    if selected_action not in valid_action_ids:
        return jsonify({"error": f"Pilihan tindakan '{selected_action}' tidak valid untuk kasus ini"}), 400

    # Validasi evidence: bersihkan duplikat dan pastikan ID bukti dikenal (termasuk bukti dari base_case)
    all_ev_opts = case.get("_all_evidence_options") or case.get("evidence_options", [])
    valid_evidence_ids = {opt["id"] for opt in all_ev_opts}
    clean_evidences = []
    invalid_evidences = sorted({eid for eid in selected_evidence if eid not in valid_evidence_ids})
    if invalid_evidences:
        return jsonify({"error": f"ID bukti tidak valid: {', '.join(invalid_evidences)}"}), 400
    for eid in selected_evidence:
        if eid not in clean_evidences:
            clean_evidences.append(eid)
    selected_evidence = clean_evidences

    # Hitung skor berdasarkan rubrik resmi
    result = calculate_score(
        case=case,
        selected_evidence=selected_evidence,
        selected_action=selected_action,
        reasoning=reasoning,
        branch_answer=branch_answer,
        phrase_selections=phrase_selections,
    )
    session["last_telemetry"] = {
        "case_id": case_id,
        "adaptive_case_id": adaptive_case_id,
        "elapsed_seconds": elapsed_seconds,
        "selected_evidence_count": len(selected_evidence),
        "score": result["total_score"],
    }
    log_player_telemetry(player_id, case_id=case_id, adaptive_case_id=adaptive_case_id,
                         elapsed_seconds=elapsed_seconds,
                         selected_evidence_count=len(selected_evidence),
                         game_score=result["total_score"])

    # NEW: Player Intelligence - BKT update with replay protection
    skill_observations = result.get("skill_observations", [])
    case_bkt_enabled = case.get("bkt_enabled", False)
    
    bkt_state_after, bkt_was_updated = pi_service.process_investigation(
        player_id=player_id,
        case_id=case_id,
        skill_observations=skill_observations,
        game_score=result["total_score"],
        selected_evidence=selected_evidence,
        selected_action=selected_action,
        case_bkt_enabled=case_bkt_enabled
    )

    # Simpan skor per kasus (mendukung perbaikan skor jika siswa mencoba ulang)
    case_scores = session.get("case_scores", {})
    old_case_score = case_scores.get(case_id, 0)
    new_case_score = result["total_score"]

    # Simpan skor terbaik untuk kasus ini
    best_case_score = max(old_case_score, new_case_score)
    case_scores[case_id] = best_case_score
    session["case_scores"] = case_scores

    # Sinkronisasi completed dan total score
    completed = list(case_scores.keys())
    session["completed"] = completed
    session["score"] = sum(case_scores.values())
    # Buka kunci konsentrasi karena kasus sudah selesai dikerjakan
    session.pop("active_case_id", None)

    # Jika siswa sudah terdaftar via Pre-Test/Feedback, perbarui skor di database
    if session.get("student_email"):
        save_participant_record({
            "email": session["student_email"],
            "name": session.get("student_name", ""),
            "phone": session.get("student_phone", ""),
            "game_score": session["score"]
        })

    # Update multiplayer room score if player is in an active room
    active_room_code = session.get("active_room_code")
    p_name = session.get("student_name") or "Detektif Siber"
    if active_room_code:
        try:
            update_room_participant_score(
                room_code=active_room_code,
                player_id=player_id,
                player_name=p_name,
                score=session["score"],
                completed_count=len(completed),
                elapsed_seconds=elapsed_seconds
            )
        except Exception as _e:
            print(f"[Leaderboard] Gagal update skor room: {_e}")

    # Update solo leaderboard
    try:
        update_solo_leaderboard(
            player_id=player_id,
            player_name=p_name,
            score=session["score"],
            completed_count=len(completed),
            elapsed_seconds=elapsed_seconds
        )
    except Exception as _e:
        print(f"[Leaderboard] Gagal update skor solo: {_e}")

    # Machine Learning Hybrid Ensemble risk prediction for end-of-case debriefing (semua 11 kasus)
    artifact = case.get("model_input") or case.get("message", "")
    sender_ctx = case.get("sender_email") or case.get("sender") or ""
    full_artifact = f"{sender_ctx} {artifact} {case.get('message', '')}".strip()
    ml_res = analyze_risk(full_artifact, selected_evidence=selected_evidence)

    from src.ml.reasoning_evaluator import compute_human_ai_alignment
    alignment = compute_human_ai_alignment(
        player_action_safe=result.get("is_safe", False),
        player_evidences=selected_evidence,
        ml_risk_score=float(ml_res.get("risk_score", 0.0)),
        reasoning_eval=result.get("ml_reasoning_eval", {})
    )

    session["last_result"] = {
        "case_id": case_id,
        "case_title": case.get("title"),
        "score_data": result,
        "total_score": session["score"],
        "completed_count": len(completed),
        "rank": determine_rank(session["score"]),
        "bkt_updated": bkt_was_updated,  # NEW: Inform frontend of replay status
        "is_replay": not bkt_was_updated and case_bkt_enabled,  # NEW: Explicit replay flag
        "ml_analysis": ml_res,
        "ml_reasoning_eval": result.get("ml_reasoning_eval"),
        "ml_alignment": alignment,
    }

    return jsonify({
        "success": True,
        "redirect": url_for("quest_result"),
        "status": "success",
        "result": session["last_result"],
        "bkt_updated": bkt_was_updated,
        "is_replay": not bkt_was_updated and case_bkt_enabled
    })


@app.route("/api/player-mastery", methods=["GET"])
def api_player_mastery():
    """Get current player's mastery summary."""
    player_id = get_or_create_player_id(session)
    pi_service = get_player_intelligence_service()
    
    mastery_summary = pi_service.get_mastery_summary(player_id)
    
    return jsonify({
        "status": "success",
        "player_id": player_id,
        "mastery": mastery_summary
    })


@app.route("/api/player-history", methods=["GET"])
def api_player_history():
    """Get chronological BKT progression history for current authenticated player."""
    player_id = get_or_create_player_id(session)
    pi_service = get_player_intelligence_service()
    history = pi_service.get_mastery_history(player_id)

    return jsonify({
        "status": "success",
        "player_id": player_id,
        "history": history
    })


@app.route("/api/player-telemetry", methods=["GET"])
def api_player_telemetry():
    player_id = get_or_create_player_id(session)
    rows = get_player_telemetry(player_id, request.args.get("limit", 50))
    return jsonify({"status":"success", "player_id":player_id, "telemetry":rows})


@app.route("/api/player-profile", methods=["GET"])
def api_player_profile():
    """Explainable player profile assembled from BKT and persisted telemetry."""
    player_id = get_or_create_player_id(session)
    mastery = get_player_intelligence_service().get_mastery_summary(player_id)
    summary = get_player_telemetry_summary(player_id)
    ranked = sorted(mastery.items(), key=lambda item: item[1].get("mastery_percent", 0))
    weakest = ranked[0][0] if ranked else None
    strongest = ranked[-1][0] if ranked else None
    if summary["attempts"] < 3:
        behavior = "Data belum cukup untuk membaca pola pemain"
    elif summary["avg_score"] < 50 and summary["avg_seconds"] < 90:
        behavior = "Cepat tetapi perlu lebih teliti"
    elif summary["avg_score"] >= 75 and summary["avg_seconds"] >= 90:
        behavior = "Teliti dan konsisten"
    elif summary["avg_score"] >= 75:
        behavior = "Cepat dan akurat"
    else:
        behavior = "Masih membutuhkan latihan bertahap"
    return jsonify({"status":"success", "player_id":player_id, "mastery":mastery,
                    "telemetry_summary":summary, "weakest_skill":weakest,
                    "strongest_skill":strongest, "behavior_profile":behavior})


@app.route("/api/recommended-case", methods=["GET"])
def api_recommended_case():
    """Get next recommended scenario dynamically based on BKT player mastery."""
    player_id = get_or_create_player_id(session)
    selector = get_adaptive_selector()
    recommendation = selector.select_next_case(player_id)

    case_payload = None
    if recommendation.get("case"):
        c = recommendation["case"]
        case_payload = {
            "case_id": c.get("case_id"),
            "title": c.get("title"),
            "location": c.get("location"),
            "location_name": c.get("location_name"),
            "artifact_type": c.get("artifact_type")
        }

    return jsonify({
        "status": "success",
        "player_id": player_id,
        "recommendation": {
            "case_id": recommendation.get("case_id"),
            "case": case_payload,
            "reason": recommendation.get("reason"),
            "strategy": recommendation.get("strategy"),
            "targeted_skill": recommendation.get("targeted_skill"),
            "mastery_snapshot": recommendation.get("mastery_snapshot"),
            "completed_cases": recommendation.get("completed_cases", [])
        }
    })


@app.route("/api/adaptive-difficulty", methods=["GET"])
def api_adaptive_difficulty():
    """Return an explainable difficulty level from the player's BKT profile."""
    player_id = get_or_create_player_id(session)
    summary = get_player_intelligence_service().get_mastery_summary(player_id)
    target_skill, target = min(
        summary.items(), key=lambda item: (item[1].get("mastery_percent", 0), item[1].get("observations", 0))
    )
    observations = int(target.get("observations", 0))
    correct = int(target.get("correct_count", 0))
    mastery = float(target.get("mastery_percent", 0)) / 100
    levels = session.setdefault("adaptive_levels", {})
    previous = int(levels.get(target_skill, 1))
    error_rate = (observations - correct) / observations if observations else 0
    accuracy = correct / observations if observations else mastery
    fuzzy_profiles = session.setdefault("fuzzy_difficulty", {})
    fuzzy = calculate_fuzzy_difficulty(
        mastery=mastery, accuracy=accuracy, observations=observations,
        recent_error_rate=error_rate,
        previous_score=float(fuzzy_profiles.get(target_skill, 25.0)),
    )
    fuzzy_profiles[target_skill] = fuzzy["score"]
    session["fuzzy_difficulty"] = fuzzy_profiles
    decision = recommend_difficulty(target_skill, mastery, observations, error_rate, previous_level=previous)
    levels[target_skill] = decision.level
    session["adaptive_levels"] = levels
    return jsonify({"status":"success", "target_skill":target_skill,
                    "difficulty_score":fuzzy["score"], "difficulty_band":fuzzy["band"],
                    "fuzzy_memberships":fuzzy["memberships"], "confidence":fuzzy["confidence"],
                    "difficulty_level":decision.level, "reason":decision.reason,
                    "observations":observations, "mastery":round(mastery * 100, 1),
                    "source":"bkt-fuzzy-adaptive-difficulty"})


@app.route("/api/cases/adaptive-generate", methods=["POST"])
def api_adaptive_case_generate():
    """Generate a validated, non-persistent case variant for the player."""
    data = request.get_json() or {}
    base_case = get_mission_by_id(data.get("case_id"))
    if not base_case:
        return jsonify({"error": "Kasus dasar tidak ditemukan"}), 404
    try:
        score = float(data.get("difficulty_score", 50))
    except (TypeError, ValueError):
        return jsonify({"error": "difficulty_score harus berupa angka"}), 400
    variant = generate_case_variant(base_case, score)
    validation = validate_case_variant(variant)
    if not validation["valid"]:
        return jsonify({"error": "Varian kasus gagal divalidasi", "validation": validation}), 422
    return jsonify({"status":"success", "case": variant, "validation": validation})


@app.route("/api/cases/adaptive-next", methods=["GET"])
def api_adaptive_next_case():
    """Select and generate the next case, respecting room selection when provided while applying BKT/Fuzzy adaptation."""
    player_id = get_or_create_player_id(session)
    completed_ids = set(session.get("completed", []))
    req_room = (request.args.get("room") or "").strip().lower()
    req_case_id = (request.args.get("case_id") or "").strip().upper()

    recommendation = get_adaptive_selector().select_next_case(player_id)
    base_case = None
    strategy = recommendation.get("strategy")
    rec_reason = recommendation.get("reason")

    # 1. Jika user memilih ruangan tertentu di peta, prioritaskan kasus milik ruangan tersebut agar cerita sinkron
    room_case_id = req_case_id or ROOM_KEY_TO_CASE_ID.get(req_room)
    if room_case_id:
        if room_case_id in completed_ids:
            return jsonify({
                "status": "closed",
                "case_id": room_case_id,
                "reason": f"Kasus {room_case_id} di ruangan ini sudah selesai & ditutup."
            }), 200
        room_mission = get_mission_by_id(room_case_id)
        if room_mission:
            base_case = room_mission
            strategy = "room_selected_adaptive"
            rec_reason = (
                f"Kasus {room_case_id} dipilih sesuai ruangan yang dikunjungi, "
                "dengan tingkat kesulitan disesuaikan otomatis oleh profil BKT & Fuzzy."
            )

    # 2. Jika tidak memilih ruangan khusus (atau ruangan tanpa kasus), pakai rekomendasi adaptif BKT
    if not base_case:
        base_case = recommendation.get("case")
        if base_case and base_case.get("case_id") in completed_ids:
            all_missions = get_all_missions()
            base_case = next((m for m in all_missions if m["case_id"] not in completed_ids), None)

    if not base_case:
        return jsonify({"status": "complete", "reason": recommendation.get("reason")}), 200

    summary = get_player_intelligence_service().get_mastery_summary(player_id)
    target_skill, target = min(summary.items(), key=lambda item: (item[1].get("mastery_percent", 0), item[1].get("observations", 0)))
    # Hitung agregat BKT seluruh 4 skill (65% rata-rata kompetensi + 35% skill terlemah) agar Fuzzy bergerak realistis
    all_vals = list(summary.values())
    total_obs = sum(int(s.get("observations", 0)) for s in all_vals)
    total_correct = sum(int(s.get("correct_count", 0)) for s in all_vals)
    avg_mastery = (sum(float(s.get("mastery_percent", 0)) for s in all_vals) / max(1, len(all_vals))) / 100.0
    weakest_mastery = float(target.get("mastery_percent", 0)) / 100.0
    blended_mastery = (avg_mastery * 0.65) + (weakest_mastery * 0.35)
    accuracy = (total_correct / total_obs) if total_obs else blended_mastery
    error_rate = ((total_obs - total_correct) / total_obs) if total_obs else 0.0
    profiles = session.setdefault("fuzzy_difficulty", {})
    prev_score = float(profiles.get("_overall", profiles.get(target_skill, 35.0)))
    fuzzy = calculate_fuzzy_difficulty(
        mastery=blended_mastery,
        accuracy=accuracy,
        observations=min(10, total_obs // 2),
        recent_error_rate=error_rate,
        previous_score=prev_score,
    )
    profiles[target_skill] = fuzzy["score"]
    profiles["_overall"] = fuzzy["score"]
    session["fuzzy_difficulty"] = profiles
    variant = generate_case_variant(base_case, fuzzy["score"])
    validation = validate_case_variant(variant)
    if not validation["valid"]:
        return jsonify({"error": "Kasus adaptif gagal divalidasi", "validation": validation}), 422
    _set_cached_adaptive_variant(variant)
    return jsonify({"status": "success", "case": variant, "target_skill": target_skill,
                    "difficulty": fuzzy, "recommendation": rec_reason,
                    "strategy": strategy, "validation": validation})


CASE_CONSEQUENCE_SIMULATIONS = {
    "Q01": {
        "headline": "Simulasi Dampak: Akun LMS Sekolah Diambil Alih!",
        "timeline": [
            "T+5 dtk: Kata sandi akun Edukasi LMS terkirim ke server domain palsu (.invalid).",
            "T+15 dtk: Penyerang login ke LMS, mengakses tugas/nilai, dan mengganti sandi pemulihan.",
            "T+1 mnt: Akun dipakai menyebarkan email phishing serupa ke teman sekelas dan guru."
        ],
        "recovery": "Jika pernah terlanjur klik/isi sandi: segera ganti password di portal resmi .sch.id dan lapor ke admin IT sekolah."
    },
    "Q02": {
        "headline": "Simulasi Dampak: Komputer Lab Terinfeksi File Berbahaya!",
        "timeline": [
            "T+3 dtk: File unduhan dari domain restore-files.invalid dieksekusi di PC laboratorium.",
            "T+20 dtk: Program jahat mengambil sesi login yang tersimpan dan menyebar ke folder berbagi lab.",
            "T+2 mnt: Perangkat lab harus dikarantina dan seluruh berkas praktikum harus dipulihkan dari backup."
        ],
        "recovery": "Putuskan jaringan komputer, jangan jalankan file .exe dari situs tidak resmi, dan hubungi teknisi lab lewat kontak resmi."
    },
    "Q03": {
        "headline": "Simulasi Dampak: Dokumen Riset Lab Bocor ke Pihak Luar!",
        "timeline": [
            "T+8 dtk: Login di tautan berbagi eksternal menyerahkan akses folder riset ke pihak tak dikenal.",
            "T+30 dtk: Data hasil penelitian siswa disalin dan izin akses diubah tanpa persetujuan guru pembimbing."
        ],
        "recovery": "Cabut akses tautan berbagi, ganti sandi akun cloud, dan konfirmasi langsung ke guru pembimbing."
    },
    "Q04": {
        "headline": "Simulasi Dampak: Database Anggota Perpustakaan Dibobol!",
        "timeline": [
            "T+6 dtk: Kredensial administrator katalog masuk ke formulir palsu library-secure.invalid.",
            "T+25 dtk: Penyerang mengakses ribuan data pribadi anggota perpustakaan (nama, NIS, kontak)."
        ],
        "recovery": "Segera nonaktifkan sesi administrator yang mencurigakan, reset sandi admin, dan lapor ke tim IT sekolah."
    },
    "Q05": {
        "headline": "Simulasi Dampak: Akun Sekolah & Data Pribadi Dicuri Modus Beasiswa!",
        "timeline": [
            "T+5 dtk: Formulir beasiswa palsu (.org) merekam email, kata sandi, dan data identitas siswa.",
            "T+30 dtk: Data dipakai untuk mengambil alih akun sekolah dan melancarkan penipuan lanjutan ke orang tua."
        ],
        "recovery": "Selalu verifikasi info beasiswa melalui pengumuman resmi sekolah atau situs dinas berakhiran .go.id / .sch.id."
    },
    "Q06": {
        "headline": "Simulasi Dampak: Kerahasiaan Arsip Konseling BK Terancam!",
        "timeline": [
            "T+6 dtk: Akun guru BK yang dimasukkan di cloud pihak ketiga langsung diambil alih penyerang.",
            "T+40 dtk: Catatan konseling sensitif siswa berisiko disalahgunakan untuk pemerasan/perundungan."
        ],
        "recovery": "Jangan pernah membuka arsip sensitif lewat tautan cloud luar; aktifkan 2FA dan hubungi IT sekolah."
    },
    "Q07": {
        "headline": "Simulasi Dampak: Kebocoran Rekam Medis Siswa di UKS!",
        "timeline": [
            "T+5 dtk: Kredensial akun UKS terekam oleh situs health-record-fix.invalid.",
            "T+30 dtk: Riwayat kesehatan dan data pribadi siswa di UKS terekspos ke pihak tidak berwenang."
        ],
        "recovery": "Verifikasi pembaruan sistem kesehatan langsung ke koordinator UKS resmi, bukan via tautan pesan mendesak."
    },
    "Q08": {
        "headline": "Simulasi Dampak: Akses Palang Parkir Otomatis Sekolah Dibajak!",
        "timeline": [
            "T+8 dtk: Password teknisi dikirim ke portal palsu campus-gate-cloud.invalid.",
            "T+35 dtk: Penyerang memperoleh kendali akses gerbang parkir kampus dari jarak jauh."
        ],
        "recovery": "Kredensial perangkat IoT/gerbang hanya dikelola lewat konsol resmi IT sekolah, tidak pernah via portal pihak ketiga."
    },
    "Q09": {
        "headline": "Simulasi Dampak: Dana Donasi & Saldo Dompet Digital Terkuras!",
        "timeline": [
            "T+4 dtk: Pemindaian stiker QR tempelan mengarahkan transfer ke rekening pribadi penipu.",
            "T+15 dtk: Memasukkan PIN pada laman palsu membahayakan saldo akun pembayaran digital."
        ],
        "recovery": "Segera ganti PIN dompet digital, laporkan transaksi ke penyedia layanan, dan copot stiker QR palsu."
    },
    "Q10": {
        "headline": "Simulasi Dampak: Pembobolan Akun Merchant & Saldo Kantin!",
        "timeline": [
            "T+5 dtk: PIN yang dimasukkan untuk 'refund fiktif' dicuri oleh situs qris-merchant-check.invalid.",
            "T+20 dtk: Penyerang menarik saldo merchant kantin dan mengunci akses kasir."
        ],
        "recovery": "Ingat: proses refund resmi TIDAK PERNAH meminta PIN atau kata sandi. Cek status hanya di aplikasi merchant resmi."
    },
    "Q11": {
        "headline": "Simulasi Dampak: Serangan Evil Twin Wi-Fi Mencuri Akun Panitia!",
        "timeline": [
            "T+4 dtk: Perangkat terhubung ke Wi-Fi tiruan (EVENT-STAFF) milik penyerang.",
            "T+15 dtk: Login di captive portal palsu langsung menyerahkan akun sekolah panitia ke penyerang."
        ],
        "recovery": "Putuskan jaringan Wi-Fi tiruan segera, ganti sandi akun sekolah, dan hanya gunakan SSID resmi terverifikasi."
    },
}


@app.route("/quest-result")
def quest_result():
    last_result = session.get("last_result")
    if not last_result:
        # Fallback jika halaman diakses langsung
        return redirect(url_for("school_map"))

    # Ensure ml_analysis is present in last_result
    if "ml_analysis" not in last_result and last_result.get("case_id"):
        case, _ = _resolve_mission_case(last_result["case_id"])
        if case:
            artifact = case.get("model_input") or case.get("message", "")
            last_result["ml_analysis"] = analyze_risk(artifact)
            session["last_result"] = last_result

    if "ml_alignment" not in last_result and last_result.get("score_data"):
        from src.ml.reasoning_evaluator import compute_human_ai_alignment
        last_result["ml_alignment"] = compute_human_ai_alignment(
            player_action_safe=last_result["score_data"].get("is_safe", False),
            player_evidences=[],
            ml_risk_score=float(last_result.get("ml_analysis", {}).get("risk_score", 60.0)),
            reasoning_eval=last_result["score_data"].get("ml_reasoning_eval", {})
        )
        session["last_result"] = last_result

    # Siapkan simulasi konsekuensi dampak nyata jika tindakan siswa tidak aman (safe-to-fail learning)
    is_safe = bool((last_result.get("score_data") or {}).get("is_safe", False))
    base_cid = str(last_result.get("case_id") or "").split("-V")[0]
    consequence_sim = None if is_safe else CASE_CONSEQUENCE_SIMULATIONS.get(base_cid)

    return render_template(
        "quest_result.html",
        result=last_result,
        consequence_sim=consequence_sim,
        score=session.get("score", 0),
        completed_count=len(session.get("completed", [])),
        total_missions=max(10, len(get_all_missions())),
    )


@app.route("/competency-report")
def competency_report():
    """Rapor Kompetensi Akhir Detektif berbasis 4 skill BKT & rekap 11 kasus."""
    player_id = get_or_create_player_id(session)
    missions = get_all_missions()
    completed_ids = set(session.get("completed", []))
    case_scores = session.get("case_scores", {})

    summary = get_player_intelligence_service().get_mastery_summary(player_id)
    skill_meta = [
        (
            "sender_verification", "Verifikasi Pengirim", "✉️",
            "Kamu teliti memeriksa alamat email asli dan membedakan domain resmi sekolah dari domain tiruan.",
            "Biasakan selalu mengecek domain setelah tanda '@' dan jangan hanya percaya nama tampilan pengirim."
        ),
        (
            "url_verification", "Verifikasi Tautan (URL)", "🔗",
            "Kamu mampu mengenali URL mencurigakan, typosquatting, serta bahaya tautan eksternal sebelum mengklik.",
            "Latih kepekaan memeriksa struktur URL (subdomain tipuan, shortlink, ekstensi asing) sebelum membuka tautan."
        ),
        (
            "social_engineering", "Deteksi Rekayasa Sosial", "🎭",
            "Kamu tidak mudah terpancing tekanan waktu mendesak, ancaman pemblokiran, atau iming-iming hadiah palsu.",
            "Waspadai kalimat mendesak ('30 menit', 'akun dikunci', 'kuota terbatas') yang sengaja dibuat agar korban panik."
        ),
        (
            "safe_decision", "Keputusan Tindakan Aman", "🛡️",
            "Kamu konsisten mengambil langkah aman dengan menolak input kredensial dan memverifikasi lewat kanal resmi.",
            "Saat ragu terhadap pesan/QR/Wi-Fi, selalu pilih verifikasi lewat kontak resmi terpisah dan jangan pernah kirim sandi/PIN."
        ),
    ]

    skills_list = []
    for key, label, icon, s_note, g_note in skill_meta:
        val = summary.get(key, {})
        pct = round(float(val.get("mastery_percent", 15.0)), 1)
        lvl = "Mahir" if pct >= 80 else "Baik" if pct >= 60 else "Berkembang" if pct >= 35 else "Perlu Latihan"
        skills_list.append({
            "key": key,
            "label": label,
            "icon": icon,
            "mastery_percent": pct,
            "level_label": lvl,
            "strength_note": s_note,
            "growth_note": g_note,
        })

    avg_mastery = round(sum(s["mastery_percent"] for s in skills_list) / len(skills_list), 1)
    strongest_skill = max(skills_list, key=lambda s: s["mastery_percent"])
    weakest_skill = min(skills_list, key=lambda s: s["mastery_percent"])

    # Hitung 4 titik poligon Radar SVG (pusat 140,115; radius maks 85px)
    p_top = 115 - (skills_list[0]["mastery_percent"] / 100.0) * 85.0
    p_right = 140 + (skills_list[1]["mastery_percent"] / 100.0) * 80.0
    p_bottom = 115 + (skills_list[2]["mastery_percent"] / 100.0) * 85.0
    p_left = 140 - (skills_list[3]["mastery_percent"] / 100.0) * 80.0
    radar_points = f"140,{p_top:.1f} {p_right:.1f},115 140,{p_bottom:.1f} {p_left:.1f},115"

    personal_tips = [
        f"Prioritas utama: {weakest_skill['growth_note']}",
        "Selalu cek akhiran domain resmi sekolah (.sch.id) atau instansi pemerintah (.go.id) sebelum login.",
        "Jangan pernah memasukkan kata sandi atau PIN lewat tautan pesan, stiker QR tempelan, atau captive portal Wi-Fi asing.",
        "Jika menerima pesan darurat/mengancam, tahan diri 10 detik lalu konfirmasi langsung lewat kontak resmi yang terpisah.",
    ]

    case_recap = [
        {
            "case_id": m["case_id"],
            "title": m.get("title", ""),
            "location_name": m.get("location_name", m.get("location", "")),
            "is_completed": m["case_id"] in completed_ids,
            "score": case_scores.get(m["case_id"], 0),
        }
        for m in missions
    ]

    return render_template(
        "competency_report.html",
        player_name=session.get("student_name") or "Detektif Siber",
        student_class=session.get("student_class", ""),
        score=session.get("score", 0),
        rank=determine_rank(session.get("score", 0)),
        completed_count=len(completed_ids),
        total_missions=max(10, len(missions)),
        skills_list=skills_list,
        avg_mastery=avg_mastery,
        strongest_skill=strongest_skill,
        weakest_skill=weakest_skill,
        radar_points=radar_points,
        personal_tips=personal_tips,
        case_recap=case_recap,
    )


# ---------------------------------------------------------------------------
# RUTE MULTIPLAYER ROOM & LEADERBOARD
# ---------------------------------------------------------------------------
@app.route("/leaderboard")
def leaderboard_view():
    """Halaman Utama Leaderboard (Solo Global & Daftar Ruangan Aktif)."""
    solo_players = get_solo_leaderboard(limit=50)
    active_rooms = get_all_active_rooms(limit=20)
    active_room_code = session.get("active_room_code")
    current_room = get_room(active_room_code) if active_room_code else None
    return render_template(
        "leaderboard.html",
        solo_players=solo_players,
        active_rooms=active_rooms,
        active_room_code=active_room_code,
        current_room=current_room,
        current_player_id=session.get("player_id"),
        score=session.get("score", 0),
        completed_count=len(session.get("completed", [])),
    )


@app.route("/multiplayer")
def multiplayer_hub():
    """Lobi Multiplayer: Buat Room baru atau Gabung ke Room yang ada."""
    active_rooms = get_all_active_rooms(limit=30)
    active_room_code = session.get("active_room_code")
    current_room = get_room(active_room_code) if active_room_code else None
    return render_template(
        "multiplayer_hub.html",
        active_rooms=active_rooms,
        current_room=current_room,
        student_name=session.get("student_name", ""),
        score=session.get("score", 0),
    )


@app.route("/api/room/create", methods=["POST"])
def api_create_room():
    """Endpoint untuk membuat room turnamen baru."""
    data = request.get_json() or {}
    room_name = (data.get("room_name") or "").strip()
    if not room_name:
        return jsonify({"error": "Nama ruangan wajib diisi"}), 400

    max_p = data.get("max_participants", 100)
    host_name = (data.get("host_name") or session.get("student_name") or "Host").strip()

    player_id = get_or_create_player_id(session)
    session["student_name"] = host_name

    try:
        room_info = create_room(
            room_name=room_name,
            host_player_id=player_id,
            host_name=host_name,
            max_participants=max_p
        )
        session["active_room_code"] = room_info["room_code"]
        join_url = url_for("room_join_landing", room_code=room_info["room_code"], _external=True)
        return jsonify({
            "success": True,
            "room": room_info,
            "join_url": join_url,
            "redirect": url_for("room_scoreboard", room_code=room_info["room_code"])
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/join/<room_code>")
def room_join_landing(room_code):
    """Halaman landing ketika siswa mengeklik tautan share room."""
    room = get_room(room_code)
    if not room:
        return render_template("room_join.html", error=f"Kode room '{room_code}' tidak ditemukan atau sudah kadaluarsa.", room=None)

    return render_template(
        "room_join.html",
        room=room,
        student_name=session.get("student_name", "")
    )


@app.route("/api/room/join", methods=["POST"])
def api_join_room():
    """Endpoint untuk bergabung ke ruang kompetisi."""
    data = request.get_json() or {}
    room_code = (data.get("room_code") or "").strip().upper()
    player_name = (data.get("player_name") or "").strip()

    if not room_code:
        return jsonify({"error": "Kode room wajib diisi"}), 400
    if not player_name:
        return jsonify({"error": "Nama peserta wajib diisi"}), 400

    player_id = get_or_create_player_id(session)
    session["student_name"] = player_name

    res = join_room(room_code=room_code, player_id=player_id, player_name=player_name)
    if not res.get("success"):
        return jsonify({"error": res.get("error", "Gagal bergabung ke room")}), 400

    session["active_room_code"] = room_code

    # Sinkronisasi skor saat ini ke room jika sudah ada skor
    if session.get("score", 0) > 0:
        update_room_participant_score(
            room_code=room_code,
            player_id=player_id,
            player_name=player_name,
            score=session["score"],
            completed_count=len(session.get("completed", [])),
            elapsed_seconds=0
        )

    return jsonify({
        "success": True,
        "room_code": room_code,
        "redirect": url_for("room_scoreboard", room_code=room_code)
    })


@app.route("/room/<room_code>")
@app.route("/room/<room_code>/leaderboard")
def room_scoreboard(room_code):
    """Halaman papan skor live suatu ruang kompetisi."""
    room = get_room(room_code)
    if not room:
        return redirect(url_for("multiplayer_hub"))

    board = get_room_leaderboard(room_code)
    join_url = url_for("room_join_landing", room_code=room["room_code"], _external=True)

    return render_template(
        "room_leaderboard.html",
        room=room,
        board=board,
        join_url=join_url,
        current_player_id=session.get("player_id"),
        active_room_code=session.get("active_room_code"),
    )


@app.route("/api/room/<room_code>/leaderboard")
def api_room_leaderboard_data(room_code):
    """API JSON papan skor room untuk polling otomatis / live update."""
    board = get_room_leaderboard(room_code)
    if "error" in board:
        return jsonify(board), 404
    return jsonify(board)


@app.route("/api/room/leave", methods=["POST"])
def api_leave_room():
    """Keluar dari room kompetisi aktif saat ini."""
    session.pop("active_room_code", None)
    return jsonify({"success": True, "redirect": url_for("school_map")})


@app.route("/pre-test")
def pre_test():
    """Halaman Tes Awal (Pre-Test) literasi keamanan digital."""
    return render_template("pre_test.html", questions=get_quiz_questions())


@app.route("/api/pre-test", methods=["POST"])
def api_pre_test():
    """Endpoint pemrosesan jawaban Pre-Test siswa."""
    data = request.get_json() or {}
    name = data.get("name", "").strip()
    email = data.get("email", "").strip()
    phone = data.get("phone", "").strip()
    answers = data.get("answers", {})

    if not answers:
        return jsonify({"error": "Jawaban kuis tidak boleh kosong"}), 400

    result = grade_quiz(answers)
    session["student_name"] = name
    session["student_email"] = email
    session["student_phone"] = phone
    session["pre_test_score"] = result["score"]
    session["pre_test_percent"] = result["percent"]

    save_participant_record({
        "name": name,
        "email": email,
        "phone": phone,
        "pre_test_score": result["score"],
        "pre_test_percent": result["percent"],
        "game_score": session.get("score", 0),
    })

    return jsonify({
        "success": True,
        "score": result["score"],
        "percent": result["percent"],
        "details": result["details"],
    })


@app.route("/post-test")
def post_test():
    """Halaman Tes Akhir (Post-Test) untuk mengukur delta literasi."""
    return render_template(
        "post_test.html",
        questions=get_quiz_questions(),
        pre_test_percent=session.get("pre_test_percent", 0.0),
    )


@app.route("/api/post-test", methods=["POST"])
def api_post_test():
    """Endpoint pemrosesan jawaban Post-Test siswa."""
    data = request.get_json() or {}
    answers = data.get("answers", {})

    if not answers:
        return jsonify({"error": "Jawaban kuis tidak boleh kosong"}), 400

    result = grade_quiz(answers)
    session["post_test_score"] = result["score"]
    session["post_test_percent"] = result["percent"]

    pre_percent = session.get("pre_test_percent", 40.0)
    delta = round(result["percent"] - pre_percent, 1)

    record_data = {
        "post_test_score": result["score"],
        "post_test_percent": result["percent"],
        "game_score": session.get("score", 0),
    }
    if session.get("student_email"):
        record_data["email"] = session["student_email"]
        record_data["name"] = session.get("student_name", "")
        record_data["phone"] = session.get("student_phone", "")

    save_participant_record(record_data)

    return jsonify({
        "success": True,
        "pre_test_percent": pre_percent,
        "post_test_percent": result["percent"],
        "delta": delta,
        "score": result["score"],
        "details": result["details"],
    })


@app.route("/feedback")
def feedback_page():
    """Halaman Formulir Umpan Balik Resmi 4 Aspek (Skala Likert 1-4)."""
    return render_template("feedback.html")


@app.route("/api/feedback", methods=["POST"])
def api_feedback():
    """Endpoint penyimpanan data kuesioner feedback peserta."""
    data = request.get_json() or {}
    name = data.get("name", "").strip() or session.get("student_name", "Peserta")
    email = data.get("email", "").strip() or session.get("student_email", "")
    phone = data.get("phone", "").strip() or session.get("student_phone", "")
    suggestions = data.get("suggestions", "").strip()

    record_data = {
        "name": name,
        "email": email,
        "phone": phone,
        "likert_edukatif": data.get("likert_edukatif", 4),
        "likert_objektif": data.get("likert_objektif", 4),
        "likert_akuntabel": data.get("likert_akuntabel", 4),
        "likert_transparan": data.get("likert_transparan", 4),
        "suggestions": suggestions,
        "pre_test_percent": session.get("pre_test_percent", 0.0),
        "post_test_percent": session.get("post_test_percent", 0.0),
        "game_score": session.get("score", 0),
    }

    save_participant_record(record_data)

    return jsonify({"success": True})


@app.route("/facilitator/login", methods=["GET", "POST"])
def facilitator_login():
    """Halaman otentikasi aman untuk fasilitator PkM dan dosen penguji."""
    error = None
    if request.method == "POST":
        validate_csrf()
        passkey = request.form.get("passkey", "").strip()
        if hmac.compare_digest(passkey, FACILITATOR_PASSKEY):
            # Session Fixation Protection: clear old session and regenerate
            session.clear()
            session["is_facilitator"] = True
            session.permanent = True
            # Re-generate player ID and CSRF token under fresh session
            get_or_create_player_id(session)
            generate_csrf_token()
            return redirect(url_for("facilitator"))
        else:
            error = "Kunci akses (passkey) salah. Silakan periksa kembali kredensial."
            
    return render_template("facilitator_login.html", error=error)


@app.route("/facilitator/logout")
def facilitator_logout():
    """Mengakhiri sesi fasilitator secara aman."""
    session.clear()
    return redirect(url_for("dashboard"))


@app.route("/facilitator")
@require_facilitator_auth
def facilitator():
    """Halaman dashboard khusus fasilitator PkM dan dosen penguji."""
    missions = get_all_missions()
    stats = calculate_evaluation_stats()
    pi_service = get_player_intelligence_service()
    bkt_overview = pi_service.get_facilitator_bkt_overview()
    return render_template(
        "facilitator.html",
        missions=missions,
        stats=stats,
        bkt_overview=bkt_overview
    )


@app.route("/api/facilitator/stats")
@require_facilitator_auth
def api_facilitator_stats():
    """Menyajikan agregasi metrik PkM dinamis dalam format JSON."""
    stats = calculate_evaluation_stats()
    pi_service = get_player_intelligence_service()
    stats["bkt_overview"] = pi_service.get_facilitator_bkt_overview()
    return jsonify(stats)


@app.route("/api/facilitator/export")
@require_facilitator_auth
def export_facilitator_csv():
    """Mengunduh file CSV rekapitulasi data PkM untuk lampiran laporan UAS."""
    csv_data = generate_csv_export()
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=rekapitulasi_pkm_cyberquest.csv"},
    )


@app.route("/reset")
def reset_session():
    """Mengatur ulang sesi permainan (kembali ke 0)."""
    session.clear()
    return redirect(url_for("dashboard"))


if __name__ == "__main__":
    # Support LAN access when host binding is enabled
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", 5000))
    debug_mode = os.environ.get("FLASK_DEBUG", "True").lower() in ("true", "1")
    app.run(host=host, port=port, debug=debug_mode)
