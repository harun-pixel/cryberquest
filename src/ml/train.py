import os
import pandas as pd
import numpy as np
import joblib
import re
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_validate
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    classification_report,
    roc_auc_score,
)


def normalize_text(value: str) -> str:
    """Normalize noisy Indonesian/English messages while preserving security cues and domain signals."""
    text = str(value or "").lower().strip()
    # 1. Preserving domain signals as explicit security cues
    text = re.sub(r"https?://[^\s/$.?#].[^\s]*\.sch\.id[^\s]*", " TOKEN_DOMAIN_SCH_RESMI ", text)
    text = re.sub(r"https?://[^\s/$.?#].[^\s]*\.go\.id[^\s]*", " TOKEN_DOMAIN_GOV_RESMI ", text)
    text = re.sub(r"https?://[^\s/$.?#].[^\s]*\.(?:invalid|xyz|top|freehost|site|me|live|cc|tk)[^\s]*", " TOKEN_DOMAIN_MENCURIGAKAN ", text)
    text = re.sub(r"https?://\S+|www\.\S+", " URLTOKEN ", text)
    # 2. Email signals
    text = re.sub(r"[\w.+-]+@[\w.-]+\.(?:sch\.id|go\.id)", " EMAIL_RESMI_TOKEN ", text)
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", " EMAILTOKEN ", text)
    # 3. Numeric tokens
    text = re.sub(r"\d+", " NUMTOKEN ", text)
    return re.sub(r"\s+", " ", text).strip()


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
DATA_RAW = os.path.join(BASE_DIR, "data", "raw", "phishing_dataset.csv")
EXPANDED_CORPUS = os.path.join(BASE_DIR, "data", "processed", "phishing_corpus_expanded.csv")
PREPARED_TRAIN = os.path.join(BASE_DIR, "data", "processed", "phishing_text_train.csv")
PREPARED_TEST = os.path.join(BASE_DIR, "data", "processed", "phishing_text_test.csv")
MODEL_OUTPUT_PATH = os.path.join(BASE_DIR, "models", "phishing_pipeline.joblib")


def train_and_evaluate(corpus_path: str = None):
    # Select best dataset source available
    if corpus_path and os.path.exists(corpus_path):
        train_path = corpus_path
    elif os.path.exists(EXPANDED_CORPUS):
        train_path = EXPANDED_CORPUS
    elif os.path.exists(PREPARED_TRAIN):
        train_path = PREPARED_TRAIN
    else:
        train_path = DATA_RAW

    print(f"[*] Membaca dataset dari: {train_path}")
    df = pd.read_csv(train_path)
    print(f"[*] Total sampel mentah: {len(df)} baris")

    required = {"text", "label"}
    if not required.issubset(df.columns):
        raise ValueError(f"Dataset wajib memiliki kolom: {sorted(required)}")

    df = df.dropna(subset=["text", "label"]).drop_duplicates(subset=["text"])
    print(f"[*] Total sampel bersih setelah deduplikasi: {len(df)} baris")
    print(f"[*] Distribusi kelas:\n{df['label'].value_counts()}")

    X = df["text"].map(normalize_text)
    y = df["label"].astype(int)

    # Stratified 80/20 train/test split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )
    print(f"[*] Data Latih: {len(X_train)} sampel | Data Uji: {len(X_test)} sampel")

    # Scikit-Learn Pipeline: TF-IDF (unigram + bigram) + Logistic Regression (balanced)
    pipeline = Pipeline([
        (
            "tfidf",
            TfidfVectorizer(
                ngram_range=(1, 2),
                lowercase=True,
                max_features=8000,
                sublinear_tf=True,
                min_df=2,
            ),
        ),
        (
            "classifier",
            LogisticRegression(
                C=1.5,
                class_weight="balanced",
                max_iter=500,
                random_state=42,
                solver="lbfgs",
            ),
        ),
    ])

    # 5-Fold Stratified Cross-Validation
    folds = min(5, int(y.value_counts().min()))
    if folds >= 2:
        cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=42)
        cv_scores = cross_validate(
            pipeline, X, y, cv=cv,
            scoring={"accuracy": "accuracy", "precision": "precision", "recall": "recall", "f1": "f1", "roc_auc": "roc_auc"},
            error_score="raise",
        )
        print("\n" + "=" * 50)
        print(f"HASIL CROSS-VALIDATION ({folds}-Fold Stratified CV):")
        print("=" * 50)
        for metric in ("accuracy", "precision", "recall", "f1", "roc_auc"):
            mean_val = cv_scores['test_' + metric].mean() * 100
            std_val = cv_scores['test_' + metric].std() * 100
            print(f"{metric.upper():12s}: {mean_val:.2f}% (±{std_val:.2f}%)")
    else:
        print("[!] Data terlalu sedikit untuk cross-validation yang stabil.")

    print("\n[*] Melatih model Scikit-Learn pada data latih...")
    pipeline.fit(X_train, y_train)

    # Evaluasi pada data uji (Holdout Test Set)
    y_pred = pipeline.predict(X_test)
    y_proba = pipeline.predict_proba(X_test)[:, 1]

    acc = accuracy_score(y_test, y_pred)
    prec = precision_score(y_test, y_pred, zero_division=0)
    rec = recall_score(y_test, y_pred, zero_division=0)
    f1 = f1_score(y_test, y_pred, zero_division=0)
    auc = roc_auc_score(y_test, y_proba)
    cm = confusion_matrix(y_test, y_pred)

    print("\n" + "=" * 50)
    print("HASIL EVALUASI MODEL (HOLDOUT TEST SET - 20%):")
    print("=" * 50)
    print(f"Accuracy  : {acc * 100:.2f}%")
    print(f"Precision : {prec * 100:.2f}%")
    print(f"Recall    : {rec * 100:.2f}%")
    print(f"F1-Score  : {f1 * 100:.2f}%")
    print(f"ROC-AUC   : {auc * 100:.2f}%")
    print("\nConfusion Matrix:")
    print(cm)
    print("\nClassification Report:")
    print(classification_report(y_test, y_pred, target_names=["Legitimate (0)", "Phishing (1)"]))
    print("=" * 50)

    # Simpan model joblib
    os.makedirs(os.path.dirname(MODEL_OUTPUT_PATH), exist_ok=True)
    joblib.dump(pipeline, MODEL_OUTPUT_PATH)
    print(f"[OK] Pipeline model Scikit-Learn berhasil disimpan ke: {MODEL_OUTPUT_PATH}\n")

    return pipeline


if __name__ == "__main__":
    train_and_evaluate()
