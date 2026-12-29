from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

SEED_EXAMPLES: tuple[tuple[str, str], ...] = (
    ("Kaufland", "Groceries"),
    ("Lidl", "Groceries"),
    ("Carrefour", "Groceries"),
    ("Mega Image", "Groceries"),
    ("Auchan", "Groceries"),
    ("Profi supermarket groceries", "Groceries"),
    ("Milk bread vegetables fruit market", "Groceries"),
    ("Rent", "Rent"),
    ("Apartment rent", "Rent"),
    ("House rent chirie", "Rent"),
    ("Monthly rent landlord lease", "Rent"),
    ("Enel", "Utilities"),
    ("Digi", "Utilities"),
    ("Electricity bill power", "Utilities"),
    ("Internet fiber mobile bill", "Utilities"),
    ("Gas heating water utilities", "Utilities"),
    ("OMV fuel", "Transport"),
    ("Petrom petrol diesel", "Transport"),
    ("Uber", "Transport"),
    ("Bolt", "Transport"),
    ("Metrorex subway bus ticket", "Transport"),
    ("Taxi train parking", "Transport"),
    ("Starbucks", "Dining"),
    ("Pizza Hut", "Dining"),
    ("Burger King McDonalds", "Dining"),
    ("Glovo", "Dining"),
    ("Tazz delivery", "Dining"),
    ("Coffee cafe restaurant lunch dinner", "Dining"),
    ("Netflix", "Entertainment"),
    ("Spotify", "Entertainment"),
    ("Cinema City", "Entertainment"),
    ("Steam", "Entertainment"),
    ("Movie concert tickets bookstore", "Entertainment"),
    ("Catena pharmacy", "Health"),
    ("HelpNet pharmacy", "Health"),
    ("Regina Maria clinic", "Health"),
    ("Doctor dentist hospital medicine", "Health"),
    ("MedLife medical tests", "Health"),
    ("eMAG", "Shopping"),
    ("Zara", "Shopping"),
    ("IKEA", "Shopping"),
    ("Decathlon", "Shopping"),
    ("Altex electronics clothes shoes", "Shopping"),
    ("Salary", "Salary"),
    ("Monthly salary", "Salary"),
    ("Paycheck wage bonus", "Salary"),
    ("Freelance client invoice", "Salary"),
    ("Payroll income deposit", "Salary"),
    ("Bank fee commission", "Other"),
    ("Gift donation transfer", "Other"),
    ("Miscellaneous other expense", "Other"),
)


class BaselineCategoryPredictor:
    def suggest(self, text: str) -> tuple[str, float] | None:
        return None

    def learn(self, text: str, category: str) -> None:
        pass


class SklearnCategoryPredictor:
    def __init__(
        self,
        model_path: Path | None = None,
        threshold: float = 0.4,
        retrain_every: int = 1,
    ) -> None:
        self._model_path = model_path
        self._threshold = threshold
        self._retrain_every = max(1, retrain_every)
        self._user_samples: list[tuple[str, str]] = []
        self._pending_updates = 0
        self._pipeline: Pipeline | None = None

        if not self._load():
            self.retrain(save=False)

    def _build_pipeline(self) -> Pipeline:
        return Pipeline(
            [
                ("tfidf", TfidfVectorizer(lowercase=True)),
                ("clf", LogisticRegression(C=20.0, max_iter=500)),
            ]
        )

    def _load(self) -> bool:
        if self._model_path is None or not self._model_path.is_file():
            return False
        try:
            payload = joblib.load(self._model_path)
            pipeline = payload["pipeline"]
            user_samples = payload.get("user_samples", [])
            if isinstance(pipeline, Pipeline) and isinstance(user_samples, list):
                self._pipeline = pipeline
                self._user_samples = list(user_samples)
                return True
        except Exception:
            return False
        return False

    def _save(self) -> None:
        if self._model_path is None or self._pipeline is None:
            return
        self._model_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {"pipeline": self._pipeline, "user_samples": self._user_samples},
            self._model_path,
        )

    def retrain(self, save: bool = True) -> None:
        texts = [t for t, _ in SEED_EXAMPLES] + [t for t, _ in self._user_samples]
        labels = [c for _, c in SEED_EXAMPLES] + [c for _, c in self._user_samples]
        weights = [1.0] * len(SEED_EXAMPLES) + [6.0] * len(self._user_samples)

        pipeline = self._build_pipeline()
        pipeline.fit(texts, labels, clf__sample_weight=weights)
        self._pipeline = pipeline
        self._pending_updates = 0
        if save:
            self._save()

    def suggest(self, text: str) -> tuple[str, float] | None:
        cleaned = text.strip()
        if not cleaned or self._pipeline is None:
            return None

        probs = self._pipeline.predict_proba([cleaned])[0]
        best_idx = int(probs.argmax())
        confidence = float(probs[best_idx])
        if confidence < self._threshold:
            return None

        category = str(self._pipeline.classes_[best_idx])
        return category, confidence

    def learn(self, text: str, category: str) -> None:
        cleaned_text = text.strip()
        cleaned_category = category.strip()
        if not cleaned_text or not cleaned_category:
            return

        self._user_samples.append((cleaned_text, cleaned_category))
        self._pending_updates += 1
        if self._pending_updates >= self._retrain_every:
            self.retrain(save=True)
