from pathlib import Path

import pytest

from spendwise.repositories.budget_repo import BudgetRepository
from spendwise.repositories.category_repo import CategoryRepository
from spendwise.repositories.transaction_repo import TransactionRepository
from spendwise.services.budget_service import BudgetService
from spendwise.services.category_service import CategoryService
from spendwise.services.transaction_service import TransactionService


def test_empty_budgets_and_progress(temp_db_path: Path) -> None:
    repo = BudgetRepository(temp_db_path)
    service = BudgetService(repo)

    assert repo.db_path == temp_db_path
    assert service.list_budgets() == []
    assert service.get_budget(1) is None
    assert service.get_month_spending_for_category(1, "2026-12") == 0
    assert service.get_budget_progress("2026-12") == []


def test_set_update_and_delete_budget(temp_db_path: Path) -> None:
    cat_repo = CategoryRepository(temp_db_path)
    cat_service = CategoryService(cat_repo)
    cats = {c.name: c.id for c in cat_service.list_categories()}
    groceries_id = cats["Groceries"]
    assert groceries_id is not None

    service = BudgetService(BudgetRepository(temp_db_path), category_repo=cat_repo)

    created = service.set_budget(groceries_id, "1000.00")
    assert created.id is not None
    assert created.category_id == groceries_id
    assert created.monthly_amount == 100000
    assert service.get_budget(groceries_id) == created
    assert len(service.list_budgets()) == 1

    updated = service.set_budget(groceries_id, 125000, amount_is_minor=True)
    assert updated.category_id == groceries_id
    assert updated.monthly_amount == 125000
    assert len(service.list_budgets()) == 1

    service.delete_budget(groceries_id)
    assert service.get_budget(groceries_id) is None

    with pytest.raises(ValueError, match="No budget found"):
        service.delete_budget(groceries_id)


def test_budget_validation_errors(temp_db_path: Path) -> None:
    cat_repo = CategoryRepository(temp_db_path)
    cat_service = CategoryService(cat_repo)
    groceries_id = next(c.id for c in cat_service.list_categories() if c.name == "Groceries")
    assert groceries_id is not None

    service = BudgetService(BudgetRepository(temp_db_path), category_repo=cat_repo)

    with pytest.raises(ValueError, match="does not exist"):
        service.set_budget(9999, "500.00")

    with pytest.raises(ValueError, match="greater than zero"):
        service.set_budget(groceries_id, "0")

    with pytest.raises(ValueError, match="greater than zero"):
        service.set_budget(groceries_id, -100, amount_is_minor=True)

    with pytest.raises(ValueError, match="greater than zero"):
        service.set_budget(groceries_id, True, amount_is_minor=True)

    with pytest.raises(ValueError, match="YYYY-MM"):
        service.get_budget_progress("2026-13")

    with pytest.raises(ValueError, match="YYYY-MM"):
        service.get_month_spending_for_category(groceries_id, "bad-month")


def test_budget_progress_and_month_spending(temp_db_path: Path) -> None:
    cat_repo = CategoryRepository(temp_db_path)
    tx_repo = TransactionRepository(temp_db_path)
    budget_repo = BudgetRepository(temp_db_path)

    cat_service = CategoryService(cat_repo)
    cats = {c.name: c.id for c in cat_service.list_categories()}
    groceries_id = cats["Groceries"]
    dining_id = cats["Dining"]
    assert groceries_id is not None
    assert dining_id is not None

    tx_service = TransactionService(tx_repo, category_repo=cat_repo)
    budget_service = BudgetService(budget_repo, category_repo=cat_repo, transaction_repo=tx_repo)

    budget_service.set_budget(groceries_id, "1000.00")
    budget_service.set_budget(dining_id, "500.00")

    tx_service.add_transaction("2026-12-01", "5000.00", "income", groceries_id)
    tx_service.add_transaction("2026-12-03", "400.00", "expense", groceries_id)
    tx_service.add_transaction("2026-12-10", "450.00", "expense", groceries_id)
    tx_service.add_transaction("2026-11-15", "300.00", "expense", groceries_id)
    tx_service.add_transaction("2026-12-05", "600.00", "expense", dining_id)

    assert budget_service.get_month_spending_for_category(groceries_id, "2026-12") == 85000
    assert budget_service.get_month_spending_for_category(groceries_id, "2026-11") == 30000

    progress = budget_service.get_budget_progress("2026-12")
    assert [p.category_name for p in progress] == ["Dining", "Groceries"]

    dining_prog, groceries_prog = progress
    assert dining_prog.spent == 60000
    assert dining_prog.monthly_amount == 50000
    assert dining_prog.ratio == pytest.approx(1.2)

    assert groceries_prog.spent == 85000
    assert groceries_prog.monthly_amount == 100000
    assert groceries_prog.ratio == pytest.approx(0.85)
