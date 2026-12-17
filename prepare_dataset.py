"""Prepare external phishing corpora for CyberQuest's text classifier.

Usage:
  python -m src.ml.prepare_dataset input1.csv input2.csv --output data/processed/phishing_text
"""
import argparse
from pathlib import Path
import pandas as pd
from sklearn.model_selection import train_test_split


def _find_column(frame, candidates):
    normalized = {str(c).strip().lower(): c for c in frame.columns}
    for name in candidates:
        if name in normalized:
            return normalized[name]
    return None


def load_one(path):
    frame = pd.read_csv(path)
    text_col = _find_column(frame, ["text", "message", "body", "email", "url", "content"])
    label_col = _find_column(frame, ["label", "class", "target", "is_phishing", "phishing"])
    if not text_col or not label_col:
        raise ValueError(f"{path}: kolom teks/label tidak ditemukan")
    out = frame[[text_col, label_col]].rename(columns={text_col: "text", label_col: "label"})
    out["text"] = out["text"].astype(str).str.strip()
    raw = out["label"].astype(str).str.lower().str.strip()
    out["label"] = raw.map({"phishing": 1, "malicious": 1, "spam": 1, "1": 1, "true": 1,
                             "legitimate": 0, "benign": 0, "ham": 0, "safe": 0, "0": 0, "false": 0})
    out = out.dropna(subset=["label"])
    out["label"] = out["label"].astype(int)
    return out


def prepare(paths, output):
    frames = [load_one(path) for path in paths]
    frame = pd.concat(frames, ignore_index=True)
    frame = frame[frame["text"].str.len() >= 5].drop_duplicates("text")
    counts = frame["label"].value_counts()
    if len(counts) == 2:
        n = int(counts.min())
        frame = pd.concat([frame[frame.label == 0].sample(n, random_state=42),
                           frame[frame.label == 1].sample(n, random_state=42)])
    train, holdout = train_test_split(frame, test_size=0.2, stratify=frame["label"], random_state=42)
    validation, test = train_test_split(holdout, test_size=0.5, stratify=holdout["label"], random_state=42)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    train.to_csv(output.with_name(output.name + "_train.csv"), index=False)
    validation.to_csv(output.with_name(output.name + "_validation.csv"), index=False)
    test.to_csv(output.with_name(output.name + "_test.csv"), index=False)
    print({"rows": len(frame), "train": len(train), "validation": len(validation), "test": len(test), "classes": frame.label.value_counts().to_dict()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", nargs="+")
    parser.add_argument("--output", default="data/processed/phishing_text")
    args = parser.parse_args()
    prepare(args.inputs, args.output)
