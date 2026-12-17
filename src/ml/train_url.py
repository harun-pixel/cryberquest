"""Train the URL-only phishing model from the CC BY 4.0 Mendeley corpus."""
from pathlib import Path
import joblib
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, roc_auc_score

BASE = Path(__file__).parents[2]
SOURCE = BASE / "data" / "external" / "url_dataset_mendeley.csv"
OUT = BASE / "models" / "url_pipeline.joblib"

def train():
    df = pd.read_csv(SOURCE).rename(columns={"url":"text", "type":"label"})
    df["text"] = df["text"].astype(str).str.strip().str.lower()
    df["label"] = df["label"].astype(str).str.lower().map({"phishing":1, "legitimate":0})
    df = df.dropna().drop_duplicates("text")
    n = min(50000, int(df.label.value_counts().min()))
    df = pd.concat([df[df.label == 0].sample(n, random_state=42), df[df.label == 1].sample(n, random_state=42)])
    x_train, x_test, y_train, y_test = train_test_split(df.text, df.label.astype(int), test_size=.2, stratify=df.label, random_state=42)
    model = Pipeline([("tfidf", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=2, max_features=10000, sublinear_tf=True)), ("classifier", LogisticRegression(max_iter=150, class_weight="balanced", solver="liblinear"))])
    model.fit(x_train, y_train)
    pred = model.predict(x_test)
    print(classification_report(y_test, pred, target_names=["Legitimate", "Phishing"]))
    print("ROC-AUC:", round(roc_auc_score(y_test, model.predict_proba(x_test)[:, 1]), 4))
    OUT.parent.mkdir(exist_ok=True)
    joblib.dump(model, OUT)
    print("saved", OUT)

if __name__ == "__main__":
    train()
