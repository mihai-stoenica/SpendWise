from pathlib import Path
from unittest.mock import MagicMock, patch

from spendwise.repositories.budget_repo import BudgetRepository
from spendwise.repositories.category_repo import CategoryRepository
from spendwise.repositories.transaction_repo import TransactionRepository
from spendwise.services.alert_service import (
    AlertService,
    format_alert_message,
    send_desktop_notification,
)
from spendwise.services.budget_service import BudgetService
from spendwise.services.category_service import CategoryService
from spendwise.services.transaction_service import TransactionService


def _setup_services(
    temp_db_path: Path,
    notifier: MagicMock | None = None,
) -> tuple[TransactionService, BudgetService, AlertService, dict[str, int]]:
    cat_repo = CategoryRepository(temp_db_path)
    tx_repo = TransactionRepository(temp_db_path)
    budget_repo = BudgetRepository(temp_db_path)

    cat_service = CategoryService(cat_repo)
    cats = {c.name: c.id for c in cat_service.list_categories() if c.id is not None}

    tx_service = TransactionService(tx_repo, category_repo=cat_repo)
    budget_service = BudgetService(budget_repo, category_repo=cat_repo, transaction_repo=tx_repo)
    alert_service = AlertService(
        budget_service=budget_service,
        category_repo=cat_repo,
        notifier=notifier or MagicMock(return_value=True),
    )
    return tx_service, budget_service, alert_service, cats


def test_alert_thresholds_79_80_100_and_no_spam(temp_db_path: Path) -> None:
    notifier = MagicMock(return_value=True)
    tx_service, budget_service, alert_service, cats = _setup_services(temp_db_path, notifier)
    groceries_id = cats["Groceries"]

    budget_service.set_budget(groceries_id, "1000.00")

    tx79 = tx_service.add_transaction("2026-12-01", "790.00", "expense", groceries_id)
    assert alert_service.evaluate_transaction(tx79) is None
    assert notifier.call_count == 0

    tx80 = tx_service.add_transaction("2026-12-02", "10.00", "expense", groceries_id)
    alert80 = alert_service.evaluate_transaction(tx80)
    assert alert80 is not None
    assert alert80.level == 80
    assert alert80.category_id == groceries_id
    assert alert80.category_name == "Groceries"
    assert alert80.spent == 80000
    assert alert80.monthly_amount == 100000
    assert "80%" in format_alert_message(alert80)
    assert notifier.call_count == 1

    tx85 = tx_service.add_transaction("2026-12-03", "50.00", "expense", groceries_id)
    assert alert_service.evaluate_transaction(tx85) is None
    assert notifier.call_count == 1

    tx100 = tx_service.add_transaction("2026-12-04", "150.00", "expense", groceries_id)
    alert100 = alert_service.evaluate_transaction(tx100)
    assert alert100 is not None
    assert alert100.level == 100
    assert alert100.spent == 100000
    assert "100%" in format_alert_message(alert100)
    assert notifier.call_count == 2

    tx110 = tx_service.add_transaction("2026-12-05", "100.00", "expense", groceries_id)
    assert alert_service.evaluate_transaction(tx110) is None
    assert notifier.call_count == 2


def test_alert_resets_when_spending_drops_and_respects_previous_spent(temp_db_path: Path) -> None:
    notifier = MagicMock(return_value=True)
    tx_service, budget_service, alert_service, cats = _setup_services(temp_db_path, notifier)
    dining_id = cats["Dining"]

    budget_service.set_budget(dining_id, "500.00")

    tx1 = tx_service.add_transaction("2026-12-01", "420.00", "expense", dining_id)
    assert tx1.id is not None
    alert = alert_service.evaluate_transaction(tx1, previous_spent=0)
    assert alert is not None
    assert alert.level == 80

    tx_service.delete_transaction(tx1.id)
    assert alert_service.check_alert(dining_id, "2026-12", send_notification=False) is None

    tx2 = tx_service.add_transaction("2026-12-02", "450.00", "expense", dining_id)
    alert_again = alert_service.evaluate_transaction(tx2, previous_spent=0)
    assert alert_again is not None
    assert alert_again.level == 80

    alert_service.reset()
    tx3 = tx_service.add_transaction("2026-12-03", "20.00", "expense", dining_id)
    assert alert_service.evaluate_transaction(tx3, previous_spent=45000) is None


def test_alert_ignores_income_uncategorized_and_unbudgeted(temp_db_path: Path) -> None:
    notifier = MagicMock(return_value=True)
    tx_service, _, alert_service, cats = _setup_services(temp_db_path, notifier)

    tx_income = tx_service.add_transaction("2026-12-01", "5000.00", "income", cats["Salary"])
    tx_uncat = tx_service.add_transaction("2026-12-02", "200.00", "expense", None)
    tx_nobudget = tx_service.add_transaction("2026-12-03", "200.00", "expense", cats["Groceries"])

    assert alert_service.evaluate_transaction(tx_income) is None
    assert alert_service.evaluate_transaction(tx_uncat) is None
    assert alert_service.evaluate_transaction(tx_nobudget) is None
    assert notifier.call_count == 0


def test_alert_notifier_failure_and_plyer_fallback(temp_db_path: Path) -> None:
    failing_notifier = MagicMock(side_effect=RuntimeError("desktop notification unavailable"))
    tx_repo = TransactionRepository(temp_db_path)
    budget_repo = BudgetRepository(temp_db_path)
    cat_repo = CategoryRepository(temp_db_path)
    cat_service = CategoryService(cat_repo)
    groceries_id = next(c.id for c in cat_service.list_categories() if c.name == "Groceries")
    assert groceries_id is not None

    tx_service = TransactionService(tx_repo, category_repo=cat_repo)
    budget_service = BudgetService(budget_repo, category_repo=cat_repo, transaction_repo=tx_repo)
    alert_service = AlertService(
        budget_service=budget_service,
        category_repo=None,
        notifier=failing_notifier,
    )

    budget_service.set_budget(groceries_id, "100.00")
    tx = tx_service.add_transaction("2026-12-01", "100.00", "expense", groceries_id)

    alert = alert_service.evaluate_transaction(tx)
    assert alert is not None
    assert alert.level == 100
    assert alert.category_name == f"Category #{groceries_id}"
    assert alert_service.notify_desktop(alert) is False

    with patch("plyer.notification.notify") as mock_notify:
        assert send_desktop_notification("Title", "Body") is True
        mock_notify.assert_called_once()

    with patch("plyer.notification.notify", side_effect=OSError("no backend")):
        assert send_desktop_notification("Title", "Body") is False
