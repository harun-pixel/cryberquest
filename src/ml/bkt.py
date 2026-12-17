"""
Bayesian Knowledge Tracing (BKT) implementation for CyberQuest AI.

BKT models player knowledge mastery per skill using 4 parameters:
- P(L0): Prior knowledge (initial probability of knowing skill)
- P(T): Learning rate (probability of transitioning from unknown to known)
- P(S): Slip rate (probability of error when skill is known)
- P(G): Guess rate (probability of correct answer when skill is unknown)

Reference: Corbett, A. T., & Anderson, J. R. (1994). Knowledge tracing: 
Modeling the acquisition of procedural knowledge.
"""

from datetime import datetime
from typing import Dict, List, Tuple

# BKT Parameters (initial values for proof-of-concept)
# These should be tuned with real player data post-UAS
BKT_PARAMS = {
    "sender_verification": {
        "P_L0": 0.15,   # Prior: some students recognize fake domains
        "P_T": 0.25,    # Moderate learning rate
        "P_S": 0.08,    # Low slip (if known, rarely mistake)
        "P_G": 0.30     # ~30% guess rate (3-4 evidence options)
    },
    "url_verification": {
        "P_L0": 0.10,   # Lower prior (URL tricks harder)
        "P_T": 0.20,    # Slower learning
        "P_S": 0.12,    # Higher slip (subtle URL tricks easy to miss)
        "P_G": 0.30
    },
    "social_engineering": {
        "P_L0": 0.08,   # Low initial awareness
        "P_T": 0.30,    # Higher learning rate (once learned, sticks)
        "P_S": 0.10,
        "P_G": 0.25
    },
    "safe_decision": {
        "P_L0": 0.20,   # Higher baseline (intuitive to report threats)
        "P_T": 0.35,    # Fastest learning
        "P_S": 0.05,    # Very low slip (if you know, you do it)
        "P_G": 0.33     # 3 action options
    }
}

SKILLS = list(BKT_PARAMS.keys())


def init_player_bkt_state() -> Dict:
    """Initialize BKT state for new player.
    
    Returns:
        dict: Initial BKT state with P(L0) for each skill
    """
    state = {}
    for skill in SKILLS:
        state[skill] = {
            "p_known": BKT_PARAMS[skill]["P_L0"],
            "observations": 0,
            "correct_count": 0,
            "last_updated": datetime.now().isoformat()
        }
    return state


def update_bkt(skill: str, correct: bool, current_p_known: float) -> float:
    """
    Update BKT estimate after one observation using Bayes' rule.
    
    Algorithm:
    1. Posterior update: P(L|observation) using Bayes
    2. Learning transition: P(L_new) = P(L|obs) + (1-P(L|obs))*P(T)
    
    Args:
        skill: Skill name (e.g., "url_verification")
        correct: Whether player answered correctly
        current_p_known: Current P(known) estimate
        
    Returns:
        float: Updated P(known) after observation, clamped to [0.01, 0.99]
    """
    params = BKT_PARAMS[skill]
    P_L = current_p_known
    P_T = params["P_T"]
    P_S = params["P_S"]
    P_G = params["P_G"]
    
    # Bayes update based on observation
    if correct:
        # P(L|correct) = P(L) * P(correct|L) / P(correct)
        # P(correct|L) = 1 - P(S)
        # P(correct|~L) = P(G)
        # P(correct) = P(L)*(1-P(S)) + (1-P(L))*P(G)
        numerator = P_L * (1 - P_S)
        denominator = P_L * (1 - P_S) + (1 - P_L) * P_G
    else:
        # P(L|incorrect) = P(L) * P(incorrect|L) / P(incorrect)
        # P(incorrect|L) = P(S)
        # P(incorrect|~L) = 1 - P(G)
        numerator = P_L * P_S
        denominator = P_L * P_S + (1 - P_L) * (1 - P_G)
    
    # Avoid division by zero
    if denominator == 0:
        P_L_posterior = P_L
    else:
        P_L_posterior = numerator / denominator
    
    # Apply learning transition: student may learn from this observation
    P_L_new = P_L_posterior + (1 - P_L_posterior) * P_T
    
    # Clamp to [0.01, 0.99] to avoid extreme values
    P_L_new = max(0.01, min(0.99, P_L_new))
    
    return P_L_new


def update_player_bkt_state(
    bkt_state: Dict, 
    observations: List[Dict]
) -> Dict:
    """
    Update player BKT state with observations from one case.
    
    Important: If multiple observations for same skill, only process once
    (aggregate beforehand or take first).
    
    Args:
        bkt_state: Current BKT state dict
        observations: List of observations from generate_skill_observations()
            [{"skill": "sender_verification", "correct": True, ...}, ...]
    
    Returns:
        dict: Updated BKT state
    """
    if not bkt_state:
        bkt_state = init_player_bkt_state()
    
    # Aggregate observations per skill (max 1 per skill per case)
    skill_results = {}
    for obs in observations:
        skill = obs["skill"]
        correct = obs["correct"]
        
        if skill not in skill_results:
            skill_results[skill] = correct
        # If multiple observations for same skill, use AND logic (all must be correct)
        else:
            skill_results[skill] = skill_results[skill] and correct
    
    # Update BKT for each skill
    for skill, correct in skill_results.items():
        if skill not in bkt_state:
            # Initialize if skill missing (defensive)
            bkt_state[skill] = {
                "p_known": BKT_PARAMS[skill]["P_L0"],
                "observations": 0,
                "correct_count": 0,
                "last_updated": datetime.now().isoformat()
            }
        
        # Update BKT estimate
        current_p_known = bkt_state[skill]["p_known"]
        new_p_known = update_bkt(skill, correct, current_p_known)
        
        # Update state
        bkt_state[skill]["p_known"] = new_p_known
        bkt_state[skill]["observations"] += 1
        if correct:
            bkt_state[skill]["correct_count"] += 1
        bkt_state[skill]["last_updated"] = datetime.now().isoformat()
    
    return bkt_state


def get_mastery_percentage(bkt_state: Dict, skill: str) -> float:
    """Convert P(known) to percentage for display.
    
    Args:
        bkt_state: Current BKT state
        skill: Skill name
        
    Returns:
        float: Mastery as percentage (0-100), rounded to 1 decimal
    """
    if skill not in bkt_state:
        return round(BKT_PARAMS[skill]["P_L0"] * 100, 1)
    return round(bkt_state[skill]["p_known"] * 100, 1)


def get_observation_status(observations_count: int) -> str:
    """
    Determine observation data status (NOT statistical confidence).
    
    Args:
        observations_count: Number of observations for this skill
        
    Returns:
        str: Status label for UI display
    """
    if observations_count == 0:
        return "no_data"
    elif observations_count < 3:
        return "insufficient"  # Need more data
    elif observations_count < 5:
        return "emerging"  # Pattern starting to emerge
    elif observations_count < 8:
        return "developing"  # Reasonable data
    else:
        return "established"  # Good data coverage


def recommend_weakest_skill(bkt_state: Dict) -> Tuple[str, float]:
    """
    Find skill with lowest mastery that has at least 1 observation.
    
    Args:
        bkt_state: Current BKT state
        
    Returns:
        tuple: (skill_name, mastery_percentage)
    """
    # Filter skills with at least 1 observation
    valid_skills = {
        skill: data for skill, data in bkt_state.items()
        if data["observations"] >= 1
    }
    
    if not valid_skills:
        # No observations yet, return first skill
        return SKILLS[0], BKT_PARAMS[SKILLS[0]]["P_L0"] * 100
    
    # Find skill with lowest P(known)
    weakest_skill = min(valid_skills.items(), key=lambda x: x[1]["p_known"])
    skill_name = weakest_skill[0]
    mastery = weakest_skill[1]["p_known"] * 100
    
    return skill_name, round(mastery, 1)
