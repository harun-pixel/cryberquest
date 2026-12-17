"""
Player Intelligence Service - Business logic for BKT integration.

Handles:
- Player BKT state management
- Investigation attempt processing
- Replay protection (first-attempt-only)
- Interaction logging
"""

from typing import Dict, List, Optional, Tuple
from datetime import datetime

from src.ml.bkt import (
    init_player_bkt_state,
    update_player_bkt_state,
    get_mastery_percentage,
    SKILLS
)
from src.player.database import (
    ensure_player_exists,
    get_bkt_state,
    save_bkt_state,
    is_case_completed,
    mark_case_completed,
    log_investigation_attempt,
    get_player_stats
)


class PlayerIntelligenceService:
    """
    Service for managing player learning state and BKT updates.
    
    Implements first-attempt-only policy with atomic replay protection.
    """
    
    def __init__(self):
        pass
    
    def get_or_init_bkt_state(self, player_id: str) -> Dict:
        """
        Get existing BKT state or initialize new one.
        
        Args:
            player_id: Player identifier
            
        Returns:
            dict: BKT state
        """
        # Ensure player exists in database
        ensure_player_exists(player_id)
        
        # Try to load existing state
        state = get_bkt_state(player_id)
        
        if state is None:
            # Initialize new state with priors
            state = init_player_bkt_state()
            save_bkt_state(player_id, state)
        
        return state
    
    def process_investigation(
        self,
        player_id: str,
        case_id: str,
        skill_observations: List[Dict],
        game_score: int,
        selected_evidence: List[str],
        selected_action: str,
        case_bkt_enabled: bool
    ) -> Tuple[Dict, bool]:
        """
        Process investigation attempt with BKT update and replay protection.
        
        Implements atomic first-attempt-only policy:
        1. Check if case already completed
        2. If not, mark as completed (atomic)
        3. Update BKT only if mark succeeded (first attempt)
        
        Args:
            player_id: Player identifier
            case_id: Case identifier
            skill_observations: Observations from calculate_score
            game_score: Total game score
            selected_evidence: Evidence IDs selected
            selected_action: Action ID selected
            case_bkt_enabled: Whether case generates BKT observations
            
        Returns:
            tuple: (bkt_state_after, bkt_was_updated)
        """
        # Get current BKT state
        bkt_state_before = self.get_or_init_bkt_state(player_id)
        
        # Determine if BKT should be updated
        should_update_bkt = case_bkt_enabled and len(skill_observations) > 0
        
        # Initialize return values
        bkt_state_after = bkt_state_before.copy()
        bkt_was_updated = False
        
        if should_update_bkt:
            # Atomic check-and-mark (replay protection)
            is_first_attempt = mark_case_completed(player_id, case_id, bkt_updated=True)
            
            if is_first_attempt:
                # First attempt - update BKT
                bkt_state_after = update_player_bkt_state(
                    bkt_state_before.copy(),
                    skill_observations
                )
                
                # Save updated state
                save_bkt_state(player_id, bkt_state_after)
                bkt_was_updated = True
            else:
                # Replay detected - do not update BKT
                bkt_was_updated = False
        else:
            # Q03 or no observations - mark completed but don't update BKT
            mark_case_completed(player_id, case_id, bkt_updated=False)
            bkt_was_updated = False
        
        # Log attempt (always, even for replays)
        log_investigation_attempt(
            player_id=player_id,
            case_id=case_id,
            selected_evidence=selected_evidence,
            selected_action=selected_action,
            game_score=game_score,
            skill_observations=skill_observations,
            bkt_updated=bkt_was_updated,
            mastery_before=self._extract_mastery_summary(bkt_state_before),
            mastery_after=self._extract_mastery_summary(bkt_state_after)
        )
        
        return bkt_state_after, bkt_was_updated
    
    def get_mastery_summary(self, player_id: str) -> Dict:
        """
        Get mastery summary for display.
        
        Args:
            player_id: Player identifier
            
        Returns:
            dict: Mastery percentages and observation counts per skill
        """
        bkt_state = self.get_or_init_bkt_state(player_id)
        
        summary = {}
        for skill in SKILLS:
            if skill in bkt_state:
                summary[skill] = {
                    'mastery_percent': get_mastery_percentage(bkt_state, skill),
                    'observations': bkt_state[skill]['observations'],
                    'correct_count': bkt_state[skill]['correct_count']
                }
            else:
                # Skill not yet tracked
                from src.ml.bkt import BKT_PARAMS
                summary[skill] = {
                    'mastery_percent': BKT_PARAMS[skill]['P_L0'] * 100,
                    'observations': 0,
                    'correct_count': 0
                }
        
        return summary
    
    def check_replay_status(self, player_id: str, case_id: str) -> bool:
        """
        Check if a case has already been completed by player.
        
        Args:
            player_id: Player identifier
            case_id: Case identifier
            
        Returns:
            bool: True if this is a replay (case already completed)
        """
        return is_case_completed(player_id, case_id)
    
    def get_player_progress(self, player_id: str) -> Dict:
        """
        Get comprehensive player progress data.
        
        Args:
            player_id: Player identifier
            
        Returns:
            dict: Progress data including stats, mastery, attempts
        """
        stats = get_player_stats(player_id)
        mastery = self.get_mastery_summary(player_id)
        
        return {
            'player_id': player_id,
            'cases_completed': stats['cases_completed'],
            'total_attempts': stats['total_attempts'],
            'mastery_summary': mastery,
            'bkt_state': stats['bkt_state']
        }

    def get_mastery_history(self, player_id: str) -> List[Dict]:
        """
        Get chronological BKT progression history for a player.
        """
        from src.player.database import get_player_mastery_history
        return get_player_mastery_history(player_id)
    
    def get_facilitator_bkt_overview(self) -> Dict:
        """
        Get aggregated facilitator metrics with Data Sufficiency enforcement.
        """
        from src.player.database import get_all_players_mastery_distribution
        return get_all_players_mastery_distribution()
    
    def _extract_mastery_summary(self, bkt_state: Dict) -> Dict:
        """
        Extract mastery percentages from BKT state for logging.
        
        Args:
            bkt_state: Full BKT state
            
        Returns:
            dict: Simplified mastery percentages
        """
        return {
            skill: round(data['p_known'] * 100, 1)
            for skill, data in bkt_state.items()
        }


# Singleton instance
_service = None

def get_player_intelligence_service() -> PlayerIntelligenceService:
    """Get singleton PlayerIntelligenceService instance."""
    global _service
    if _service is None:
        _service = PlayerIntelligenceService()
    return _service
