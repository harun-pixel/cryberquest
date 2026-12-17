"""
src/game/scoring.py
===================
Hybrid ML Scoring & Intelligent Answer Evaluation Engine (Phase S02).

Menggabungkan Rule-Based Guardrails dengan ML/NLP (TF-IDF N-gram & Cosine Similarity)
untuk menghitung persentase pemahaman kasus (Case Understanding: 0 - 100%).

Komponen Penilaian:
1. Evidence Selection (30%)
2. Action Decision    (30%)
3. Reasoning Quality  (30%)
4. Risk Understanding (10%)
Total: 100%
"""

import re
from typing import Dict, List, Any, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Konfigurasi Bobot Penilaian Global (Konfigurabel)
SCORING_WEIGHTS = {
    "evidence": 0.30,
    "action": 0.30,
    "reasoning": 0.30,
    "risk_understanding": 0.10,
}

# Pola frasa anjuran berbahaya yang membatalkan penalaran secara instan
DANGEROUS_REASONING_PATTERNS = [
    "klik saja", "buka saja", "masukkan password", "berikan password", "beri password",
    "kirim otp", "berikan otp", "transfer uang sekarang", "transfer saja",
    "bukan bahaya", "tidak berbahaya", "aman untuk diklik", "aman diklik",
    "langsung klik", "ikuti instruksi", "abaikan peringatan", "tidak usah lapor"
]

# Konsep inti keamanan siber per pilar
CORE_SECURITY_CONCEPTS = {
    "source_verification": [
        "domain", "url", "link", "tautan", "pengirim", "resmi", "palsu", "tiruan",
        "spoofing", "header", "alamat", "kontak", "saluran resmi"
    ],
    "threat_mechanism": [
        "phishing", "malware", "virus", "trojan", "ransomware", "keylogger",
        "urgensi", "mendesak", "panik", "ancaman", "manipulasi", "social engineering"
    ],
    "credential_protection": [
        "password", "kata sandi", "sandi", "otp", "kredensial", "pin", "token",
        "login", "rahasia", "akses", "otentikasi"
    ],
    "safe_mitigation": [
        "lapor", "laporkan", "verifikasi", "konfirmasi", "isolasi", "cabut",
        "blokir", "hubungi", "guru", "admin", "staf it", "simpan bukti"
    ]
}


class HybridScoringEngine:
    """Mesin evaluasi hybrid rule-based dan NLP untuk investigasi CyberQuest AI."""

    def __init__(self, weights: Dict[str, float] = None):
        self.weights = weights or SCORING_WEIGHTS

    def evaluate_evidence(self, case: dict, selected_evidence: List[str]) -> Tuple[float, Dict[str, Any]]:
        """Mengevaluasi pemilihan bukti investigasi (0.0 - 1.0).

        Penalti diterapkan jika pemain memilih distraktor atau brute-force semua bukti.
        Apresiasi diberikan jika pemain berhasil membedakan artefak normal vs anomali.
        """
        correct_evidences = set(case.get("evidence_key", []))
        player_evidences = set(selected_evidence or [])

        if not correct_evidences:
            return 1.0, {"hits": 0, "false_positives": 0, "missed": [], "correctly_filtered_normal": True}

        hits = len(correct_evidences.intersection(player_evidences))
        false_positives = len(player_evidences.difference(correct_evidences))
        missed = list(correct_evidences.difference(player_evidences))

        # Deteksi opsi normal/distraktor di case
        normal_opts = {opt["id"] for opt in case.get("evidence_options", []) if opt.get("nature") == "normal" or opt["id"] == "E6"}
        normal_selected = normal_opts.intersection(player_evidences)
        correctly_filtered_normal = bool(normal_opts and not normal_selected)

        # Formula rasio: penalti proporsional untuk distraktor
        raw_ratio = (hits - (1.0 * false_positives)) / len(correct_evidences)
        evidence_ratio = max(0.0, min(1.0, raw_ratio))

        # Catatan edukatif
        notes = []
        if normal_selected:
            notes.append("Perhatian: Anda menandai elemen komunikasi wajar/normal sebagai ancaman (alarm palsu). Penyerang memang sering meniru tata bahasa formal, namun formalitas itu sendiri bukan bukti anomali teknis.")
        elif correctly_filtered_normal:
            notes.append("Cermat: Anda berhasil mengenali elemen wajar dan tidak terjebak menandai salam/format normal sebagai ancaman.")

        if missed:
            notes.append(f"Terdapat {len(missed)} bukti penting yang terlewatkan dalam investigasi Anda.")

        details = {
            "hits": hits,
            "false_positives": false_positives,
            "missed": missed,
            "normal_selected": list(normal_selected),
            "correctly_filtered_normal": correctly_filtered_normal,
            "educational_notes": notes,
            "is_brute_force": len(player_evidences) >= len(case.get("evidence_options", [])) and false_positives > 0
        }
        return round(evidence_ratio, 3), details

    def evaluate_action(self, case: dict, selected_action: str) -> Tuple[float, bool, Dict[str, Any]]:
        """Mengevaluasi ketepatan tindakan pemain (0.0 - 1.0)."""
        action_key = case.get("action_key")
        is_safe = (selected_action == action_key)

        consequence_data = case.get("consequence", {}).get(selected_action, {
            "title": "Investigasi Ditutup",
            "impact": "Tindakan telah dievaluasi oleh sistem keamanan sekolah.",
            "is_safe": is_safe
        })

        score_ratio = 1.0 if is_safe else 0.0
        return score_ratio, is_safe, consequence_data

    def evaluate_reasoning_semantic(self, case: dict, reasoning: str, selected_action: str) -> Tuple[float, str, str]:
        """Evaluasi penalaran pemain menggunakan NLP/TF-IDF Cosine Similarity & Rule Guardrails.

        Returns: (score_ratio: 0.0 - 1.0, category: str, feedback: str)
        Kategori: 'Correct', 'Partially Correct', 'Incorrect', 'Uncertain'
        """
        clean = (reasoning or "").strip().lower()
        if len(clean) < 10:
            return 0.0, "Incorrect", "Alasan terlalu singkat. Berikan penjelasan analisis minimal 10 karakter."

        # Cek spam / karakter repetitif
        unique_chars = len(set(clean.replace(" ", "")))
        if unique_chars < 5:
            return 0.0, "Incorrect", "Alasan tidak terstruktur atau berupa karakter acak."

        # Rule Guardrail 1: Deteksi frasa anjuran berbahaya
        for dp in DANGEROUS_REASONING_PATTERNS:
            if dp in clean:
                return 0.0, "Incorrect", f"Alasan ditolak karena menganjurkan tindakan berbahaya ('{dp}')."

        # Rule Guardrail 2: Jika tindakan salah, penalaran tidak boleh bernilai positif
        action_key = case.get("action_key")
        if selected_action and action_key and selected_action != action_key:
            return 0.0, "Incorrect", "Penalaran tidak selaras dengan respon penanganan insiden yang aman."

        # ML Semantic Matching menggunakan model NLP Reasoning Evaluator Scikit-Learn
        from src.ml.reasoning_evaluator import evaluate_student_reasoning
        ml_eval = evaluate_student_reasoning(clean, case)

        tier = ml_eval.get("quality_tier", "intuitive_guess")
        if tier == "analytical_strong":
            score_ratio = 1.0
            category = "Correct"
            fb = ml_eval.get("feedback_diagnosis", "Analisis tepat dan berbasis bukti teknis nyata.")
        elif tier == "intuitive_guess":
            score_ratio = 0.25
            category = "Partially Correct"
            fb = ml_eval.get("feedback_diagnosis", "Analisis bersifat umum/intuitif. Sebutkan bukti indikator spesifik.")
        elif tier == "misconception":
            score_ratio = 0.1
            category = "Uncertain"
            fb = ml_eval.get("feedback_diagnosis", "Alasan menyoroti hal yang bukan bukti ancaman sebenarnya.")
        elif tier == "invalid_gibberish":
            score_ratio = 0.0
            category = "Incorrect"
            fb = ml_eval.get("feedback_diagnosis", "Alasan tidak valid atau berupa ketikan acak tanpa analisis.")
        else:
            score_ratio = 0.0
            category = "Incorrect"
            fb = "Alasan belum menyertakan indikator keamanan siber yang relevan dengan kasus ini."

        return score_ratio, category, fb

    def evaluate_risk_understanding(self, case: dict, selected_evidence: List[str], selected_action: str, reasoning: str) -> float:
        """Menilai pemahaman risiko secara hybrid (0.0 - 1.0).

        Pemain dianggap memahami risiko jika memilih tindakan aman dan mampu
        mengidentifikasi minimal satu bukti kunci serta memberikan analisis dasar.
        """
        is_safe = (selected_action == case.get("action_key"))
        if not is_safe:
            return 0.0

        from src.ml.reasoning_evaluator import evaluate_student_reasoning
        ml_eval = evaluate_student_reasoning(reasoning or "", case)
        if ml_eval.get("quality_tier") == "invalid_gibberish":
            return 0.0

        correct_evidences = set(case.get("evidence_key", []))
        player_evidences = set(selected_evidence or [])
        has_key_evidence = len(correct_evidences.intersection(player_evidences)) >= 1

        clean = (reasoning or "").strip().lower()
        has_risk_words = any(w in clean for w in ["risiko", "bahaya", "ancaman", "curiga", "palsu", "tiruan", "phishing", "bocor", "rugi", "domain", "tautan", "sandi", "password", "pin"])

        if is_safe and has_key_evidence and (has_risk_words or ml_eval.get("quality_tier") == "analytical_strong"):
            return 1.0
        elif is_safe and (has_key_evidence or has_risk_words):
            return 0.6
        return 0.2

    def compute_hybrid_evaluation(self, case: dict, selected_evidence: List[str], selected_action: str, reasoning: str, branch_answer: str = None, phrase_selections: list = None) -> Dict[str, Any]:
        """Menghitung evaluasi menyeluruh kasus investigasi."""
        # 1. Evidence
        ev_ratio, ev_details = self.evaluate_evidence(case, selected_evidence)
        ev_pct = round(ev_ratio * 100, 1)

        # 2. Action
        act_ratio, is_safe, consequence_data = self.evaluate_action(case, selected_action)
        # Kasus bercabang
        if case.get("has_branching") and branch_answer:
            branch_opts = case.get("branch_question", {}).get("options", [])
            branch_correct = any(opt["id"] == branch_answer and opt.get("is_correct") for opt in branch_opts)
            if not branch_correct and act_ratio > 0:
                act_ratio = 0.5
        act_pct = round(act_ratio * 100, 1)

        # 3. Reasoning
        from src.ml.reasoning_evaluator import evaluate_student_reasoning
        ml_reasoning_eval = evaluate_student_reasoning(reasoning, case)
        rea_ratio, rea_cat, rea_fb = self.evaluate_reasoning_semantic(case, reasoning, selected_action)
        rea_pct = round(rea_ratio * 100, 1)

        # 4. Risk Understanding
        risk_ratio = self.evaluate_risk_understanding(case, selected_evidence, selected_action, reasoning)
        risk_pct = round(risk_ratio * 100, 1)

        # Total Persentase Pemahaman Kasus (Case Understanding: 0 - 100%)
        w = self.weights
        total_pct = round(
            (ev_ratio * w["evidence"] +
             act_ratio * w["action"] +
             rea_ratio * w["reasoning"] +
             risk_ratio * w["risk_understanding"]) * 100,
            1
        )
        total_pct = max(0.0, min(100.0, total_pct))

        # Poin mentah untuk kompatibilitas ke belakang (0 - 5 poin)
        # Evidence (0-2), Action (0-2), Reasoning (0-1)
        is_gibberish = (ml_reasoning_eval.get("quality_tier") == "invalid_gibberish")
        raw_evidence_score = 2 if ev_ratio >= 0.8 else (1 if ev_ratio >= 0.4 else 0)
        raw_action_score = 2 if act_ratio >= 1.0 else (1 if act_ratio >= 0.5 else 0)
        if is_gibberish and raw_action_score > 1:
            # Cegah poin penuh dari tebak tombol jika alasan diketik ngasal/gibberish
            raw_action_score = 1
        raw_reasoning_score = 1 if rea_ratio >= 0.75 else 0
        raw_total_score = raw_evidence_score + raw_action_score + raw_reasoning_score

        if is_gibberish and is_safe:
            consequence_data = dict(consequence_data)
            consequence_data["title"] = "Tindakan Tepat, Namun Alasan Tidak Valid (Asal Ketik)"
            consequence_data["impact"] = "Kamu memilih tombol mitigasi yang aman, tetapi menuliskan alasan acak/tidak bermakna. Detektif siber wajib mampu menjelaskan bukti ancaman secara logis."

        # Status evaluasi berbasis performa
        if is_gibberish:
            status_label = "Alasan Tidak Valid — Perlu Analisis Bukti"
            status_grade = "needs_improvement"
        elif total_pct >= 80 and is_safe:
            status_label = "Pemahaman Sangat Baik"
            status_grade = "excellent"
        elif total_pct >= 50 and is_safe:
            status_label = "Pemahaman Cukup"
            status_grade = "moderate"
        else:
            status_label = "Perlu Remediasi Keamanan"
            status_grade = "needs_improvement"

        # Kekuatan & kekurangan
        strengths = []
        weaknesses = []
        if ev_ratio >= 0.8:
            strengths.append("Identifikasi artefak dan bukti digital lengkap dan teliti.")
        elif ev_details["missed"]:
            weaknesses.append(f"Terdapat {len(ev_details['missed'])} tanda bahaya penting yang belum ditandai.")

        if is_safe:
            strengths.append("Mengambil langkah mitigasi yang aman sesuai prosedur sekolah.")
        else:
            weaknesses.append("Keputusan tindakan berpotensi membahayakan data atau sistem.")

        if rea_ratio >= 0.5:
            strengths.append("Penalaran logis dan mencakup prinsip keamanan siber.")
        else:
            weaknesses.append("Penjelasan analisis alasan belum mencantumkan indikator ancaman spesifik.")

        return {
            "case_understanding_percent": total_pct,
            "status_label": status_label,
            "status_grade": status_grade,
            "is_safe": is_safe,
            "consequence": consequence_data,
            "components": {
                "evidence": {"percent": ev_pct, "weight": int(w["evidence"] * 100), "score": raw_evidence_score, "max": 2},
                "action": {"percent": act_pct, "weight": int(w["action"] * 100), "score": raw_action_score, "max": 2},
                "reasoning": {"percent": rea_pct, "weight": int(w["reasoning"] * 100), "score": raw_reasoning_score, "max": 1, "category": rea_cat},
                "risk_understanding": {"percent": risk_pct, "weight": int(w["risk_understanding"] * 100)},
            },
            "feedback": {
                "reasoning_feedback": rea_fb,
                "strengths": strengths,
                "weaknesses": weaknesses,
            },
            "ml_reasoning_eval": ml_reasoning_eval,
            # Kompatibilitas ke belakang untuk test suite eksisting
            "evidence_score": raw_evidence_score,
            "action_score": raw_action_score,
            "reasoning_score": raw_reasoning_score,
            "reasoning_feedback": rea_fb,
            "total_score": raw_total_score,
            "max_score": 5,
            "missed_evidences": ev_details["missed"],
            "missed_evidence_names": [
                "Domain Pengirim" if "pengirim" in opt.get("label", "").lower() or "email" in opt.get("label", "").lower()
                else "Permintaan Kredensial" if "kredensial" in opt.get("label", "").lower() or "data sensitif" in opt.get("label", "").lower()
                else "Tautan Berbahaya" if "tautan" in opt.get("label", "").lower() or "url" in opt.get("label", "").lower()
                else "Anomali Log" if "anomali" in opt.get("label", "").lower() or "log" in opt.get("label", "").lower()
                else "Tekanan Urgensi" if "urgensi" in opt.get("label", "").lower()
                else opt.get("label", opt["id"])
                for opt in case.get("evidence_options", []) if opt["id"] in ev_details["missed"]
            ],
            "learning": case.get("learning", {}),
        }

