import json
import os

DATA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "data",
    "cases",
    "missions.json",
)


def get_all_missions():
    """Memuat semua data kasus dari file JSON."""
    if not os.path.exists(DATA_PATH):
        return []
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[Game Engine] Error memuat kasus: {e}")
        return []


def get_mission_by_id(case_id: str):
    """Mengambil spesifik satu misi berdasarkan case_id."""
    missions = get_all_missions()
    for m in missions:
        if m.get("case_id") == case_id:
            return m
    return None


def generate_skill_observations(case: dict, selected_evidence: list, selected_action: str) -> list:
    """Generate BKT observations from player's evidence selection and action.
    
    Important rules:
    - Only generate observations for BKT-enabled cases
    - Max 1 observation per skill per case
    - Evidence observations: only from correct evidence items (evidence_key)
    - Action observation: only tests safe_decision
    - Distractors (not in evidence_key) are ignored for BKT
    
    Args:
        case: Case dict with bkt_enabled, skill_mapping, evidence_key
        selected_evidence: List of evidence IDs player selected
        selected_action: Action ID player selected
        
    Returns:
        list: Observations for BKT update
            [{"skill": "sender_verification", "correct": True, "source": "evidence", "evidence_id": "E1"}, ...]
    """
    observations = []
    
    # Skip if not BKT-enabled case (e.g., Q03)
    if not case.get("bkt_enabled", False):
        return observations
    
    # Evidence-based observations
    skill_mapping = case.get("skill_mapping", {})
    evidence_key = case.get("evidence_key", [])
    
    # Only iterate correct evidence (ground truth)
    for evidence_id in evidence_key:
        if evidence_id in skill_mapping:
            skills = skill_mapping[evidence_id]
            is_selected = evidence_id in selected_evidence
            
            # Generate observation for each skill this evidence tests
            for skill in skills:
                observations.append({
                    "skill": skill,
                    "correct": is_selected,
                    "source": "evidence",
                    "evidence_id": evidence_id
                })
    
    # Action-based observation (safe_decision)
    skills_tested = case.get("skills_tested", [])
    if "safe_decision" in skills_tested:
        observations.append({
            "skill": "safe_decision",
            "correct": selected_action == case.get("action_key"),
            "source": "action",
            "action_selected": selected_action
        })
    
    return observations


def evaluate_reasoning(case: dict, reasoning: str, selected_action: str = None) -> tuple[int, str]:
    """Mengevaluasi kualitas argumentasi/alasan pemain berdasarkan rubrik:
    - Tidak boleh kosong dan minimal 10 karakter.
    - Tidak boleh teks repetitif tanpa makna (misal 'aaaaaaaaaa').
    - Mengandung substansi keamanan atau indikator dari reasoning_rubric.
    - Menolak penalaran yang justru menganjurkan tindakan berbahaya/kompromi.
    - Jika tindakan yang dipilih berbahaya/salah, penalaran tidak boleh bernilai positif
      bila isinya mendukung tindakan salah tersebut.
    Returns: (score: 0 atau 1, feedback: str)
    """
    clean = (reasoning or "").strip().lower()
    if len(clean) < 10:
        return 0, "Alasan terlalu singkat. Berikan penjelasan analisis minimal 10 karakter."

    # Deteksi teks repetitif/spam
    unique_chars = len(set(clean.replace(" ", "")))
    if unique_chars < 5:
        return 0, "Alasan tidak terstruktur atau berupa karakter acak. Tuliskan analisis keamanan nyata."

    # Deteksi frasa berbahaya / anjuran kompromi yang bertentangan dengan keamanan
    dangerous_patterns = [
        "klik saja", "buka saja", "masukkan password", "berikan password", "beri password",
        "kirim otp", "berikan otp", "transfer uang sekarang", "transfer saja",
        "bukan bahaya", "tidak berbahaya", "aman untuk diklik", "aman diklik",
        "langsung klik", "ikuti instruksi", "abaikan peringatan"
    ]
    for dp in dangerous_patterns:
        if dp in clean:
            return 0, f"Analisis ditolak: alasan menganjurkan tindakan berisiko ('{dp}')."

    # Jika tindakan yang dipilih bukan tindakan aman ('action_key'), penalaran tidak boleh mendapatkan poin penuh
    # jika bertentangan dengan prinsip keamanan kasus
    correct_action = case.get("action_key")
    if selected_action and correct_action and selected_action != correct_action:
        return 0, "Analisis tidak sejalan dengan tindakan penanganan insiden yang aman."

    # Kosakata umum indikasi ancaman & keamanan siber
    general_security_keywords = {
        "domain", "url", "link", "tautan", "resmi", "palsu", "tiruan", "phishing",
        "otp", "password", "kata sandi", "sandi", "kredensial", "login", "rahasia",
        "urgensi", "mendesak", "waktu", "jam", "segera", "blokir", "darurat",
        "verifikasi", "konfirmasi", "hubungi", "lapor", "guru", "admin", "staf", "it",
        "lampiran", "file", "exe", "zip", "virus", "malware", "unduh", "bahaya",
        "transfer", "dana", "uang", "rekening", "kas", "pembina", "kuota", "hadiah",
        "valid", "kemdikbud", "puspresnas", "dinas", "bukan", "mencurigakan", "scam"
    }

    # Kata kunci kontekstual dari rubrik kasus
    rubric_keywords = set()
    for item in case.get("reasoning_rubric", []):
        for word in item.lower().replace("/", " ").replace("(", " ").replace(")", " ").split():
            if len(word) >= 4:
                rubric_keywords.add(word)

    combined_keywords = general_security_keywords.union(rubric_keywords)
    matched = [kw for kw in combined_keywords if kw in clean]

    if len(matched) >= 1:
        return 1, f"Analisis tepat. Indikator relevan teridentifikasi ({', '.join(matched[:3])})."
    else:
        return 0, "Alasan belum menyertakan indikasi keamanan spesifik (seperti domain, kata sandi, batas waktu, atau verifikasi pihak resmi)."


def calculate_score(case: dict, selected_evidence: list, selected_action: str, reasoning: str, branch_answer: str = None, phrase_selections: list = None) -> dict:
    """Menghitung skor berdasarkan rubrik resmi dan Hybrid Scoring Engine (Phase S02).
    
    Menghasilkan:
    - Metrik persentase pemahaman kasus (0 - 100%)
    - Rincian bobot 4 komponen (Evidence, Action, Reasoning, Risk Understanding)
    - Poin mentah kompatibilitas ke belakang (0 - 5 poin)
    - Observasi BKT untuk 4 canonical skills
    """
    from src.game.scoring import HybridScoringEngine
    scoring_engine = HybridScoringEngine()
    hybrid_res = scoring_engine.compute_hybrid_evaluation(
        case=case,
        selected_evidence=selected_evidence,
        selected_action=selected_action,
        reasoning=reasoning,
        branch_answer=branch_answer,
        phrase_selections=phrase_selections
    )

    # Generate BKT observations
    skill_observations = generate_skill_observations(case, selected_evidence, selected_action)
    hybrid_res["skill_observations"] = skill_observations

    return hybrid_res


def determine_rank(total_score: int, max_score: int = 50) -> str:
    """Menentukan gelar detektif berdasarkan total skor."""
    ratio = total_score / max_score if max_score > 0 else 0
    if ratio >= 0.85:
        return "Penjaga Siber Utama (Cyber Guardian)"
    elif ratio >= 0.70:
        return "Spesialis Keamanan (Security Specialist)"
    elif ratio >= 0.50:
        return "Detektif Muda (Junior Investigator)"
    else:
        return "Kadet Pemula (Trainee Cadet)"
