from pathlib import Path

import pandas as pd

from spendwise.ml.forecaster import BaselineSpendingForecaster, SklearnSpendingForecaster


def test_forecaster_empty_and_invalid_inputs() -> None:
    sklearn_forecaster = SklearnSpendingForecaster()
    baseline_forecaster = BaselineSpendingForecaster()

    for forecaster in (sklearn_forecaster, baseline_forecaster):
        empty_res = forecaster.forecast(pd.DataFrame(columns=["month", "category", "amount"]))
        assert empty_res.total_forecast == 0
        assert empty_res.per_category == {}
        assert empty_res.low_confidence is True

        wrong_cols = forecaster.forecast(pd.DataFrame({"foo": [1, 2]}))
        assert wrong_cols.total_forecast == 0
        assert wrong_cols.low_confidence is True


def test_sklearn_forecaster_under_three_months_falls_back_to_average() -> None:
    history = pd.DataFrame(
        [
            {"month": "2026-10", "category": "Groceries", "amount": 20000},
            {"month": "2026-11", "category": "Groceries", "amount": 40000},
            {"month": "2026-10", "category": "Rent", "amount": 100000},
            {"month": "2026-11", "category": "Rent", "amount": 100000},
        ]
    )

    result = SklearnSpendingForecaster().forecast(history)
    assert result.low_confidence is True
    assert result.per_category == {"Groceries": 30000, "Rent": 100000}
    assert result.total_forecast == 130000


def test_sklearn_forecaster_linear_regression_and_clamping(tmp_path: Path) -> None:
    history = pd.DataFrame(
        [
            {"month": "2026-09", "category": "Groceries", "amount": 10000},
            {"month": "2026-10", "category": "Groceries", "amount": 20000},
            {"month": "2026-11", "category": "Groceries", "amount": 30000},
            {"month": "2026-09", "category": "Shopping", "amount": 30000},
            {"month": "2026-10", "category": "Shopping", "amount": 15000},
            {"month": "2026-11", "category": "Shopping", "amount": 0},
        ]
    )

    model_file = tmp_path / "models" / "forecaster.joblib"
    result = SklearnSpendingForecaster(model_path=model_file).forecast(history)

    assert result.low_confidence is False
    assert result.per_category["Groceries"] == 40000
    assert result.per_category["Shopping"] == 0
    assert result.total_forecast == 40000
    assert model_file.is_file()


def test_baseline_forecaster_uses_average() -> None:
    history = pd.DataFrame(
        [
            {"month": "2026-09", "category": "Dining", "amount": 10000},
            {"month": "2026-10", "category": "Dining", "amount": 20000},
            {"month": "2026-11", "category": "Dining", "amount": 30000},
        ]
    )

    result = BaselineSpendingForecaster().forecast(history)
    assert result.low_confidence is True
    assert result.per_category == {"Dining": 20000}
    assert result.total_forecast == 20000
