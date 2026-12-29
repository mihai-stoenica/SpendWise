from pathlib import Path

from spendwise.ml.categorizer import SklearnCategoryPredictor


def test_seed_suggestions_and_low_confidence_threshold() -> None:
    predictor = SklearnCategoryPredictor()

    groceries = predictor.suggest("Kaufland 85 RON")
    assert groceries is not None
    assert groceries[0] == "Groceries"
    assert groceries[1] >= 0.4

    transport = predictor.suggest("Uber ride to airport")
    assert transport is not None
    assert transport[0] == "Transport"

    salary = predictor.suggest("Monthly salary deposit")
    assert salary is not None
    assert salary[0] == "Salary"

    assert predictor.suggest("   ") is None
    assert predictor.suggest("xyzzy qwerty 98765") is None


def test_learn_persists_and_reloads_model(tmp_path: Path) -> None:
    model_path = tmp_path / "models" / "categorizer.joblib"
    predictor = SklearnCategoryPredictor(model_path=model_path)

    predictor.learn("   ", "Gym")
    predictor.learn("WorldClass membership", "   ")
    assert not model_path.exists()

    predictor.learn("WorldClass fitness membership", "Gym")
    assert model_path.is_file()

    suggestion = predictor.suggest("WorldClass fitness membership")
    assert suggestion is not None
    assert suggestion[0] == "Gym"

    reloaded = SklearnCategoryPredictor(model_path=model_path)
    reloaded_suggestion = reloaded.suggest("WorldClass fitness membership")
    assert reloaded_suggestion is not None
    assert reloaded_suggestion[0] == "Gym"


def test_corrupted_model_file_falls_back_to_seed(tmp_path: Path) -> None:
    model_path = tmp_path / "models" / "categorizer.joblib"
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_text("not a valid joblib file", encoding="utf-8")

    predictor = SklearnCategoryPredictor(model_path=model_path)
    suggestion = predictor.suggest("Lidl groceries")
    assert suggestion is not None
    assert suggestion[0] == "Groceries"


def test_retrain_every_batches_updates(tmp_path: Path) -> None:
    model_path = tmp_path / "models" / "categorizer.joblib"
    predictor = SklearnCategoryPredictor(model_path=model_path, retrain_every=2)

    predictor.learn("Vet clinic checkup", "Pets")
    assert not model_path.exists()

    predictor.learn("Vet clinic food", "Pets")
    assert model_path.is_file()
    suggestion = predictor.suggest("Vet clinic checkup")
    assert suggestion is not None
    assert suggestion[0] == "Pets"
