"""Quality audit for phishing training data."""
import argparse
from pathlib import Path
import pandas as pd


def audit(path: str) -> dict:
    frame = pd.read_csv(path)
    required = {"text", "label"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"Kolom wajib hilang: {missing}")
    text = frame["text"].astype(str).str.strip()
    labels = pd.to_numeric(frame["label"], errors="coerce")
    result = {
        "rows": int(len(frame)),
        "classes": {str(k): int(v) for k, v in labels.value_counts(dropna=False).to_dict().items()},
        "missing_text": int(frame["text"].isna().sum()),
        "invalid_labels": int(labels.isna().sum()),
        "duplicate_text": int(text.duplicated().sum()),
        "empty_text": int((text == "").sum()),
        "avg_chars": round(float(text.str.len().mean()), 1),
        "source": str(Path(path).resolve()),
    }
    result["balanced"] = len(set(result["classes"].values())) <= 1 or max(result["classes"].values()) / max(1, min(result["classes"].values())) <= 1.5
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", default="data/raw/phishing_dataset.csv")
    args = parser.parse_args()
    import json
    print(json.dumps(audit(args.path), indent=2, ensure_ascii=False))
