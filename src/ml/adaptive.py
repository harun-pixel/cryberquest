"""
Adaptive Scenario Intelligence Module.

Provides rule-based case recommendations based on BKT player mastery estimates.
This is an educational scaffolding system, not an external black-box machine learning model.
"""

from typing import Dict, List, Optional
import os
import json

from src.ml.bkt import SKILLS
from src.game.engine import get_all_missions, get_mission_by_id
from src.player.database import is_case_completed, get_player_stats
from src.player.intelligence import get_player_intelligence_service

# Threshold of observations per skill to be considered "sufficient data" for confidence
SUFFICIENT_DATA_OBSERVATIONS = 2

# Fixed diagnostic cold-start sequence for new players or players with insufficient data
COLD_START_SEQUENCE = ["Q01", "Q02", "Q04", "Q05"]


def get_completed_cases_for_player(player_id: str) -> List[str]:
    """
    Get list of case_ids already completed by player (first attempt recorded).
    """
    missions = get_all_missions()
    completed = []
    for m in missions:
        cid = m.get("case_id")
        if cid and is_case_completed(player_id, cid):
            completed.append(cid)
    return completed


def get_case_target_skills(case: dict) -> List[str]:
    """
    Extract skills tested by this case.
    """
    if not case.get("bkt_enabled", False):
        return []
    
    target_skills = set()
    skill_mapping = case.get("skill_mapping", {})
    for evidence_id, mapped in skill_mapping.items():
        if isinstance(mapped, list):
            target_skills.update(mapped)
        elif isinstance(mapped, str):
            target_skills.add(mapped)
    
    # All BKT-enabled cases test safe_decision on action
    target_skills.add("safe_decision")
    return sorted(list(target_skills))


class AdaptiveScenarioSelector:
    """
    Rule-based scenario selector based on BKT knowledge state.
    """

    def __init__(self, pi_service=None):
        self.pi_service = pi_service or get_player_intelligence_service()

    def identify_weakest_skills(self, bkt_state: Dict) -> List[Dict]:
        """
        Rank skills by mastery probability (lowest first).
        Tie-breaking rule:
        1. Lowest p_known
        2. Fewer observations (higher uncertainty)
        3. Deterministic order in SKILLS list
        
        Returns:
            list of dict: [{"skill": skill, "p_known": p, "observations": obs, "has_sufficient_data": bool}, ...]
        """
        skill_ranks = []
        for skill in SKILLS:
            s_data = bkt_state.get(skill, {})
            p_known = s_data.get("p_known", 0.0)
            obs = s_data.get("observations", 0)
            has_sufficient = obs >= SUFFICIENT_DATA_OBSERVATIONS
            skill_ranks.append({
                "skill": skill,
                "p_known": p_known,
                "observations": obs,
                "has_sufficient_data": has_sufficient
            })

        # Sort with deterministic tie-breaking
        skill_ranks.sort(key=lambda x: (x["p_known"], x["observations"], SKILLS.index(x["skill"])))
        return skill_ranks

    def has_sufficient_baseline_data(self, bkt_state: Dict) -> bool:
        """
        Check if player has accumulated sufficient baseline observations.
        Requires at least 2 observations on at least 2 distinct skills.
        """
        skills_with_data = sum(
            1 for s in SKILLS if bkt_state.get(s, {}).get("observations", 0) >= SUFFICIENT_DATA_OBSERVATIONS
        )
        return skills_with_data >= 2

    def select_next_case(self, player_id: str) -> Dict:
        """
        Select the next recommended case for the player based on BKT state.

        Returns:
            dict: {
                "case_id": str or None,
                "case": dict or None,
                "reason": str,
                "strategy": "cold_start" | "weakest_skill" | "fallback" | "all_completed",
                "targeted_skill": str or None,
                "mastery_snapshot": dict,
                "completed_cases": list
            }
        """
        missions = get_all_missions()
        bkt_state = self.pi_service.get_or_init_bkt_state(player_id)
        completed_cases = get_completed_cases_for_player(player_id)
        completed_set = set(completed_cases)

        # Available cases pool (excluding bonus case Q03 from standard adaptive recommendation, and completed cases)
        available_cases = [
            m for m in missions
            if m.get("case_id") != "Q03" and m.get("case_id") not in completed_set
        ]

        if not available_cases:
            # Check if Q03 is available as a bonus
            q03 = get_mission_by_id("Q03")
            if q03 and "Q03" not in completed_set:
                return {
                    "case_id": "Q03",
                    "case": q03,
                    "reason": "Semua kasus kurikulum adaptif telah diselesaikan. Kasus bonus Q03 siap dicoba.",
                    "strategy": "bonus",
                    "targeted_skill": None,
                    "mastery_snapshot": {s: bkt_state[s]["p_known"] for s in SKILLS if s in bkt_state},
                    "completed_cases": completed_cases
                }
            return {
                "case_id": None,
                "case": None,
                "reason": "Seluruh skenario investigasi telah diselesaikan pemain.",
                "strategy": "all_completed",
                "targeted_skill": None,
                "mastery_snapshot": {s: bkt_state[s]["p_known"] for s in SKILLS if s in bkt_state},
                "completed_cases": completed_cases
            }

        # Strategy 1: Cold-start diagnostic sequence if baseline data is insufficient
        if not self.has_sufficient_baseline_data(bkt_state):
            for candidate_id in COLD_START_SEQUENCE:
                if candidate_id not in completed_set:
                    candidate_case = get_mission_by_id(candidate_id)
                    if candidate_case:
                        return {
                            "case_id": candidate_id,
                            "case": candidate_case,
                            "reason": (
                                f"Data observasi awal belum mencukupi. Menjalankan alur diagnostik "
                                f"cold-start pada kasus {candidate_id} untuk mengkalibrasi kompetensi."
                            ),
                            "strategy": "cold_start",
                            "targeted_skill": None,
                            "mastery_snapshot": {s: bkt_state[s]["p_known"] for s in SKILLS if s in bkt_state},
                            "completed_cases": completed_cases
                        }

        # Strategy 2: Adaptive selection targeting weakest skill
        ranked_skills = self.identify_weakest_skills(bkt_state)
        for skill_info in ranked_skills:
            target_skill = skill_info["skill"]
            # Find candidate cases testing this target skill
            matching_cases = []
            for m in available_cases:
                tested_skills = get_case_target_skills(m)
                if target_skill in tested_skills:
                    matching_cases.append(m)
            
            if matching_cases:
                # Deterministic selection: pick the earliest available case id (e.g. Q01 < Q02 < Q05)
                matching_cases.sort(key=lambda x: x.get("case_id", ""))
                selected = matching_cases[0]
                p_percent = round(skill_info["p_known"] * 100, 1)
                return {
                    "case_id": selected["case_id"],
                    "case": selected,
                    "reason": (
                        f"Direkomendasikan untuk memperkuat kompetensi '{target_skill}' "
                        f"dengan estimasi penguasaan {p_percent}% ({skill_info['observations']} observasi)."
                    ),
                    "strategy": "weakest_skill",
                    "targeted_skill": target_skill,
                    "mastery_snapshot": {s: bkt_state[s]["p_known"] for s in SKILLS if s in bkt_state},
                    "completed_cases": completed_cases
                }

        # Strategy 3: Fallback - pick first available case
        fallback_case = sorted(available_cases, key=lambda x: x.get("case_id", ""))[0]
        return {
            "case_id": fallback_case["case_id"],
            "case": fallback_case,
            "reason": "Rekomendasi fallback: Memilih kasus investigasi berikutnya yang belum diselesaikan.",
            "strategy": "fallback",
            "targeted_skill": None,
            "mastery_snapshot": {s: bkt_state[s]["p_known"] for s in SKILLS if s in bkt_state},
            "completed_cases": completed_cases
        }


# Singleton helper
_selector_instance = None

def get_adaptive_selector() -> AdaptiveScenarioSelector:
    global _selector_instance
    if _selector_instance is None:
        _selector_instance = AdaptiveScenarioSelector()
    return _selector_instance

