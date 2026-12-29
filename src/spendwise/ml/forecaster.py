from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from spendwise.models import ForecastResult

MIN_MONTHS_FOR_REGRESSION = 3


def _prepare_monthly_pivot(history: Any) -> pd.DataFrame:
    if history is None or not isinstance(history, pd.DataFrame) or history.empty:
        return pd.DataFrame()

    required = {"month", "category", "amount"}
    if not required.issubset(history.columns):
        return pd.DataFrame()

    grouped = (
        history.groupby(["month", "category"], as_index=False)["amount"]
        .sum()
        .pivot(index="month", columns="category", values="amount")
        .fillna(0.0)
        .sort_index()
    )
    return grouped


class BaselineSpendingForecaster:
    def forecast(self, history: Any) -> ForecastResult:
        pivot = _prepare_monthly_pivot(history)
        if pivot.empty:
            return ForecastResult(total_forecast=0, per_category={}, low_confidence=True)

        per_category: dict[str, int] = {}
        for category in sorted(pivot.columns):
            mean_val = float(pivot[category].mean())
            per_category[str(category)] = max(0, int(round(mean_val)))

        return ForecastResult(
            total_forecast=sum(per_category.values()),
            per_category=per_category,
            low_confidence=True,
        )


class SklearnSpendingForecaster:
    def __init__(self, model_path: Path | None = None) -> None:
        self._model_path = model_path

    def forecast(self, history: Any) -> ForecastResult:
        pivot = _prepare_monthly_pivot(history)
        if pivot.empty:
            return ForecastResult(total_forecast=0, per_category={}, low_confidence=True)

        num_months = len(pivot.index)
        if num_months < MIN_MONTHS_FOR_REGRESSION:
            per_category: dict[str, int] = {}
            for category in sorted(pivot.columns):
                mean_val = float(pivot[category].mean())
                per_category[str(category)] = max(0, int(round(mean_val)))
            return ForecastResult(
                total_forecast=sum(per_category.values()),
                per_category=per_category,
                low_confidence=True,
            )

        x_train = np.arange(num_months, dtype=float).reshape(-1, 1)
        x_next = np.array([[float(num_months)]])
        per_category = {}
        fitted_models: dict[str, LinearRegression] = {}

        for category in sorted(pivot.columns):
            y_train = pivot[category].to_numpy(dtype=float)
            model = LinearRegression()
            model.fit(x_train, y_train)
            predicted = float(model.predict(x_next)[0])
            per_category[str(category)] = max(0, int(round(predicted)))
            fitted_models[str(category)] = model

        if self._model_path is not None:
            self._model_path.parent.mkdir(parents=True, exist_ok=True)
            joblib.dump(fitted_models, self._model_path)

        return ForecastResult(
            total_forecast=sum(per_category.values()),
            per_category=per_category,
            low_confidence=False,
        )
