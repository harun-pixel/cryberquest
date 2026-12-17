"""Continuous fuzzy difficulty controller for adaptive investigations."""

def _ramp(value, start, end):
    if end <= start:
        return 1.0 if value >= end else 0.0
    return max(0.0, min(1.0, (value - start) / (end - start)))


def calculate_fuzzy_difficulty(*, mastery, accuracy, observations, recent_error_rate,
                               previous_score=50.0):
    """Return a smooth 0..100 difficulty score and explainable memberships."""
    mastery = max(0.0, min(1.0, float(mastery)))
    accuracy = max(0.0, min(1.0, float(accuracy)))
    error_rate = max(0.0, min(1.0, float(recent_error_rate)))
    confidence = _ramp(observations, 0, 5)

    low_mastery = 1.0 - _ramp(mastery, 0.30, 0.62)
    high_mastery = _ramp(mastery, 0.48, 0.88)
    stable_success = _ramp(accuracy, 0.55, 0.90) * (1.0 - _ramp(error_rate, 0.20, 0.50))
    struggle = max(low_mastery, _ramp(error_rate, 0.25, 0.68))

    # Smooth progression across all 4 bands: dukungan (<40), latihan (40-64), tantangan (65-81), expert (>=82)
    target = 30.0 + (high_mastery * 46.0) + (stable_success * 22.0) - (struggle * 24.0)
    score = previous_score + (target - previous_score) * max(0.35, confidence)
    score = round(max(15.0, min(95.0, score)), 1)
    return {
        "score": score,
        "confidence": round(confidence, 3),
        "memberships": {
            "mastery_low": round(low_mastery, 3),
            "mastery_high": round(high_mastery, 3),
            "stable_success": round(stable_success, 3),
            "struggle": round(struggle, 3),
        },
        "band": "rendah" if score < 40 else "menengah" if score < 70 else "tinggi",
    }
