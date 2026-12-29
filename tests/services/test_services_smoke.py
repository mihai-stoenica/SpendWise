from pathlib import Path

from spendwise.repositories.budget_repo import BudgetRepository
from spendwise.repositories.category_repo import CategoryRepository
from spendwise.repositories.transaction_repo import TransactionRepository
from spendwise.services.alert_service import AlertService
from spendwise.services.budget_service import BudgetService
from spendwise.services.category_service import DEFAULT_CATEGORIES, CategoryService
from spendwise.services.export_service import ExportService
from spendwise.services.forecast_service import ForecastService
from spendwise.services.profile_service import ProfileService
from spendwise.services.report_service import ReportService
from spendwise.services.transaction_service import TransactionService


def test_service_classes_instantiate(temp_db_path: Path) -> None:
    tx_repo = TransactionRepository(temp_db_path)
    tx_service = TransactionService(tx_repo)
    budget_service = BudgetService(BudgetRepository(temp_db_path))
    assert ProfileService() is not None
    assert CategoryService(CategoryRepository(temp_db_path)) is not None
    assert tx_service is not None
    assert budget_service is not None
    assert AlertService(budget_service) is not None
    assert ForecastService(tx_repo) is not None
    assert ExportService(tx_repo) is not None
    assert ReportService(tx_service) is not None
    assert "Groceries" in DEFAULT_CATEGORIES
