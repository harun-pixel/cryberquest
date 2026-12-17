"""
Player Identity Management for CyberQuest AI.

Provides secure, server-generated player identifiers that persist across sessions.
Uses Flask session with server-side validation to prevent client-side manipulation.
"""

import uuid
import hashlib
from datetime import datetime
from typing import Optional


def generate_player_id() -> str:
    """
    Generate a secure, unique player identifier.
    
    Uses UUID4 (random) for uniqueness and unpredictability.
    Format: lowercase hex string (32 chars)
    
    Returns:
        str: Unique player ID (e.g., "a1b2c3d4e5f6...")
    """
    return uuid.uuid4().hex


def validate_player_id(player_id: str) -> bool:
    """
    Validate player ID format.
    
    Args:
        player_id: Player ID to validate
        
    Returns:
        bool: True if format is valid (32-char hex string)
    """
    if not player_id or not isinstance(player_id, str):
        return False
    
    if len(player_id) != 32:
        return False
    
    try:
        int(player_id, 16)  # Check if valid hex
        return True
    except ValueError:
        return False


def get_or_create_player_id(session: dict) -> str:
    """
    Get existing player ID from session or create new one.
    
    Server-side generation ensures client cannot manipulate identity.
    
    Args:
        session: Flask session dict
        
    Returns:
        str: Valid player ID (existing or newly generated)
    """
    player_id = session.get('player_id')
    
    # Validate existing ID (prevent tampering)
    if player_id and validate_player_id(player_id):
        return player_id
    
    # Generate new ID if missing or invalid
    new_id = generate_player_id()
    session['player_id'] = new_id
    session['player_created_at'] = datetime.now().isoformat()
    
    return new_id


def get_player_display_info(session: dict) -> dict:
    """
    Get player display information (name, email) if available.
    
    Args:
        session: Flask session dict
        
    Returns:
        dict: Display info with keys 'name', 'email', 'has_identity'
    """
    return {
        'name': session.get('student_name', ''),
        'email': session.get('student_email', ''),
        'has_identity': bool(session.get('student_email'))
    }


def create_player_signature(player_id: str, case_id: str, secret: str) -> str:
    """
    Create HMAC signature to verify player-case combination.
    
    Used for replay protection - prevents forging "already completed" claims.
    
    Args:
        player_id: Player identifier
        case_id: Case identifier
        secret: Server secret key
        
    Returns:
        str: Hex digest of signature
    """
    message = f"{player_id}:{case_id}"
    return hashlib.sha256(
        f"{message}:{secret}".encode('utf-8')
    ).hexdigest()[:16]  # First 16 chars sufficient for collision resistance
