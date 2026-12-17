"""Smoke-test fuzzy difficulty behavior for representative player profiles."""
from src.ml.fuzzy_difficulty import calculate_fuzzy_difficulty

PROFILES = {
    "pemula": (0.20, 0.30, 1, 0.70),
    "cepat_ceroboh": (0.48, 0.50, 6, 0.50),
    "teliti": (0.78, 0.85, 8, 0.15),
    "ahli": (0.94, 0.95, 12, 0.05),
}

if __name__ == "__main__":
    for name, (mastery, accuracy, observations, errors) in PROFILES.items():
        result = calculate_fuzzy_difficulty(mastery=mastery, accuracy=accuracy,
                                            observations=observations,
                                            recent_error_rate=errors)
        print(name, result["score"], result["band"])
