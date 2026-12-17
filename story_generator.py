"""Case-grounded conversation generator.

This is a small, locally trained retrieval model: TF-IDF selects dialogue
patterns from the story corpus, while case slots keep every line grounded.
It is intentionally separate from the phishing classifier.
"""
import json
import secrets
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class StoryGenerator:
    def __init__(self, corpus_path=None):
        path = corpus_path or Path(__file__).parents[2] / "data" / "cases" / "story_dialogues.json"
        self.examples = json.loads(Path(path).read_text(encoding="utf-8"))
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), lowercase=True)
        self.matrix = self.vectorizer.fit_transform([f"{x['room']} {x['tags']}" for x in self.examples])

    def generate(self, *, case_id, title, room, name, role, dialogue, focus):
        query = self.vectorizer.transform([f"{room} {title} {dialogue}"])
        scores = cosine_similarity(query, self.matrix).ravel()
        ranked = scores.argsort()[::-1]
        best = self.examples[int(ranked[0])]
        alternatives = [self.examples[int(i)] for i in ranked[:3] if self.examples[int(i)]["room"] == best["room"] or best["room"] == "generic"]
        pattern = secrets.choice(alternatives or [best])
        opening = pattern["opening"].format(name=name)
        probe = pattern["probe"].format(focus=focus.lower())
        return {
            "case_id": case_id,
            "case_title": title,
            "turns": [
                {"speaker":"Andi", "avatar":"🧑🏻‍🎓", "line":opening},
                {"speaker":name, "avatar":"🧑🏻", "line":dialogue},
                {"speaker":"Andi", "avatar":"🧑🏻‍🎓", "line":probe},
                {"speaker":name, "avatar":"🧑🏻", "line":f"Sebagai {role.lower()}, aku akan bantu memastikan petunjuknya tercatat dan tidak berubah."},
                {"speaker":"Andi", "avatar":"🧑🏻‍🎓", "line":f"Oke. Kita lanjutkan investigasi {case_id} secara hati-hati dan hanya memakai bukti yang relevan."}
            ],
            "story_version": secrets.token_hex(4),
            "generator": "tfidf-story-retriever"
        }


story_generator = StoryGenerator()
