from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

from spendwise.ml.forecaster import BaselineSpendingForecaster
from spendwise.models import ForecastResult
from spendwise.repositories.budget_repo import BudgetRepository
from spendwise.repositories.category_repo import CategoryRepository
from spendwise.repositories.transaction_repo import TransactionRepository
from spendwise.services.budget_service import BudgetService
from spendwise.services.category_service import CategoryService
from spendwise.services.forecast_service import ForecastService
from spendwise.services.transaction_service import TransactionService


def test_forecast_service_empty_state_and_december_rollover(temp_db_path: Path) -> None:
    tx_repo = TransactionRepository(temp_db_path)
    service = ForecastService(tx_repo)

    raw = service.get_forecast()
    assert raw.total_forecast == 0
    assert raw.per_category == {}
    assert raw.low_confidence is True

    summary = service.get_forecast_summary(reference_date=date(2026, 12, 15))
    assert summary.next_month == "2027-01"
    assert summary.months_of_data == 0
    assert summary.total_forecast == 0
    assert summary.total_budget == 0
    assert summary.low_confidence is True
    assert summary.comparisons == []


def test_forecast_service_with_three_months_and_budget_comparison(temp_db_path: Path) -> None:
    cat_repo = CategoryRepository(temp_db_path)
    tx_repo = TransactionRepository(temp_db_path)
    budget_repo = BudgetRepository(temp_db_path)

    cat_service = CategoryService(cat_repo)
    cats = {c.name: c.id for c in cat_service.list_categories() if c.id is not None}

    tx_service = TransactionService(tx_repo, category_repo=cat_repo)
    budget_service = BudgetService(budget_repo, category_repo=cat_repo, transaction_repo=tx_repo)

    tx_service.add_transaction("2026-09-01", "5000.00", "income", cats["Salary"])
    tx_service.add_transaction("2026-09-10", "800.00", "expense", cats["Groceries"])
    tx_service.add_transaction("2026-10-10", "900.00", "expense", cats["Groceries"])
    tx_service.add_transaction("2026-11-10", "1000.00", "expense", cats["Groceries"])

    tx_service.add_transaction("2026-09-15", "200.00", "expense", cats["Dining"])
    tx_service.add_transaction("2026-10-15", "200.00", "expense", cats["Dining"])
    tx_service.add_transaction("2026-11-15", "200.00", "expense", cats["Dining"])

    budget_service.set_budget(cats["Groceries"], "1000.00")
    budget_service.set_budget(cats["Rent"], "1500.00")

    service = ForecastService(
        transaction_repo=tx_repo,
        category_repo=cat_repo,
        budget_repo=budget_repo,
    )
    summary = service.get_forecast_summary()

    assert summary.next_month == "2026-12"
    assert summary.months_of_data == 3
    assert summary.low_confidence is False
    assert summary.total_forecast == 130000
    assert summary.total_budget == 250000

    by_name = {c.category_name: c for c in summary.comparisons}
    assert by_name["Groceries"].predicted_amount == 110000
    assert by_name["Groceries"].budget_amount == 100000
    assert by_name["Groceries"].difference == 10000

    assert by_name["Dining"].predicted_amount == 20000
    assert by_name["Dining"].budget_amount is None
    assert by_name["Dining"].difference is None

    assert by_name["Rent"].predicted_amount == 0
    assert by_name["Rent"].budget_amount == 150000
    assert by_name["Rent"].difference == -150000


def test_forecast_service_with_mock_and_baseline_forecaster(temp_db_path: Path) -> None:
    tx_repo = TransactionRepository(temp_db_path)
    tx_service = TransactionService(tx_repo)
    tx_service.add_transaction("2026-11-05", "150.00", "expense", None)

    mock_forecaster = MagicMock()
    mock_forecaster.forecast.return_value = ForecastResult(
        total_forecast=25000,
        per_category={"Uncategorized": 25000},
        low_confidence=True,
    )

    service = ForecastService(transaction_repo=tx_repo, forecaster=mock_forecaster)
    result = service.get_forecast()
    assert result.total_forecast == 25000
    mock_forecaster.forecast.assert_called_once()

    baseline_service = ForecastService(
        transaction_repo=tx_repo,
        forecaster=BaselineSpendingForecaster(),
    )
    baseline_res = baseline_service.get_forecast()
    assert baseline_res.total_forecast == 15000
    assert baseline_res.low_confidence is True
