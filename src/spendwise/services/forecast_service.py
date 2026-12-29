from collections import defaultdict
from dataclasses import dataclass
from datetime import date as dt_date

import pandas as pd

from spendwise.ml.forecaster import SklearnSpendingForecaster
from spendwise.ml.interfaces import SpendingForecaster
from spendwise.models import ForecastResult
from spendwise.repositories.budget_repo import BudgetRepository
from spendwise.repositories.category_repo import CategoryRepository
from spendwise.repositories.transaction_repo import TransactionRepository


@dataclass(frozen=True)
class CategoryForecastComparison:
    category_name: str
    predicted_amount: int
    budget_amount: int | None
    difference: int | None


@dataclass(frozen=True)
class ForecastSummary:
    next_month: str
    total_forecast: int
    total_budget: int
    low_confidence: bool
    months_of_data: int
    comparisons: list[CategoryForecastComparison]


def _next_month_str(month: str) -> str:
    year_str, mon_str = month.split("-")
    year = int(year_str)
    mon = int(mon_str)
    if mon == 12:
        return f"{year + 1:04d}-01"
    return f"{year:04d}-{mon + 1:02d}"


class ForecastService:
    def __init__(
        self,
        transaction_repo: TransactionRepository,
        category_repo: CategoryRepository | None = None,
        budget_repo: BudgetRepository | None = None,
        forecaster: SpendingForecaster | None = None,
    ) -> None:
        self._tx_repo = transaction_repo
        self._cat_repo = category_repo
        self._budget_repo = budget_repo
        self._forecaster: SpendingForecaster = (
            forecaster if forecaster is not None else SklearnSpendingForecaster()
        )

    def _category_names_by_id(self) -> dict[int, str]:
        if self._cat_repo is None:
            return {}
        return {c.id: c.name for c in self._cat_repo.list_all() if c.id is not None}

    def build_monthly_history(self) -> pd.DataFrame:
        cat_names = self._category_names_by_id()
        totals: dict[tuple[str, str], int] = defaultdict(int)

        for tx in self._tx_repo.list_all():
            if tx.type != "expense":
                continue
            month_key = tx.date[:7]
            cat_name = (
                cat_names.get(tx.category_id, "Uncategorized")
                if tx.category_id is not None
                else "Uncategorized"
            )
            totals[(month_key, cat_name)] += tx.amount

        rows = [
            {"month": month, "category": category, "amount": amount}
            for (month, category), amount in sorted(totals.items())
        ]
        return pd.DataFrame(rows, columns=["month", "category", "amount"])

    def get_forecast(self) -> ForecastResult:
        history = self.build_monthly_history()
        return self._forecaster.forecast(history)

    def get_forecast_summary(self, reference_date: dt_date | None = None) -> ForecastSummary:
        history = self.build_monthly_history()
        if history.empty:
            months_of_data = 0
            anchor = reference_date or dt_date.today()
            next_month = _next_month_str(anchor.strftime("%Y-%m"))
        else:
            unique_months = sorted(history["month"].unique())
            months_of_data = len(unique_months)
            next_month = _next_month_str(str(unique_months[-1]))

        result = self._forecaster.forecast(history)

        cat_names = self._category_names_by_id()
        budgets_by_name: dict[str, int] = {}
        if self._budget_repo is not None:
            for budget in self._budget_repo.list_all():
                name = cat_names.get(budget.category_id, f"Category #{budget.category_id}")
                budgets_by_name[name] = budget.monthly_amount

        all_categories = set(result.per_category.keys()) | set(budgets_by_name.keys())
        comparisons: list[CategoryForecastComparison] = []
        for cat_name in all_categories:
            predicted = result.per_category.get(cat_name, 0)
            budget_amt = budgets_by_name.get(cat_name)
            diff = (predicted - budget_amt) if budget_amt is not None else None
            comparisons.append(
                CategoryForecastComparison(
                    category_name=cat_name,
                    predicted_amount=predicted,
                    budget_amount=budget_amt,
                    difference=diff,
                )
            )

        comparisons.sort(key=lambda c: (-c.predicted_amount, c.category_name.lower()))

        return ForecastSummary(
            next_month=next_month,
            total_forecast=result.total_forecast,
            total_budget=sum(budgets_by_name.values()),
            low_confidence=result.low_confidence,
            months_of_data=months_of_data,
            comparisons=comparisons,
        )
