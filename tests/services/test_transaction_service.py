from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from spendwise.repositories.category_repo import CategoryRepository
from spendwise.repositories.transaction_repo import TransactionRepository
from spendwise.services.category_service import CategoryService
from spendwise.services.transaction_service import (
    TransactionService,
    format_minor_amount,
    parse_amount_to_minor,
)


def test_parse_and_format_minor_amounts() -> None:
    assert parse_amount_to_minor("12.34") == 1234
    assert parse_amount_to_minor("12,50") == 1250
    assert parse_amount_to_minor(10) == 1000
    assert parse_amount_to_minor(Decimal("99.99")) == 9999
    assert format_minor_amount(1234) == "12.34"
    assert format_minor_amount(0) == "0.00"
    assert format_minor_amount(-505) == "-5.05"


def test_parse_invalid_amounts_raise() -> None:
    with pytest.raises(ValueError, match="positive number"):
        parse_amount_to_minor(True)

    with pytest.raises(ValueError, match="cannot be empty"):
        parse_amount_to_minor("   ")

    with pytest.raises(ValueError, match="Invalid amount"):
        parse_amount_to_minor("abc")

    with pytest.raises(ValueError, match="Invalid amount"):
        parse_amount_to_minor("NaN")

    with pytest.raises(ValueError, match="greater than zero"):
        parse_amount_to_minor("0")

    with pytest.raises(ValueError, match="greater than zero"):
        parse_amount_to_minor("-15.00")


def test_empty_transactions_and_summary(temp_db_path: Path) -> None:
    tx_repo = TransactionRepository(temp_db_path)
    service = TransactionService(tx_repo)

    assert tx_repo.db_path == temp_db_path
    assert service.list_transactions() == []
    assert service.get_summary() == {"income": 0, "expense": 0, "balance": 0}
    assert service.get_available_months() == []
    assert service.get_spending_by_category() == {}
    assert service.get_monthly_income_vs_expense() == []
    assert service.get_balance_over_time() == []


def test_add_get_update_delete_transaction_and_summary(temp_db_path: Path) -> None:
    cat_repo = CategoryRepository(temp_db_path)
    cat_service = CategoryService(cat_repo)
    categories = {c.name: c.id for c in cat_service.list_categories()}

    tx_service = TransactionService(TransactionRepository(temp_db_path), category_repo=cat_repo)

    salary = tx_service.add_transaction(
        date="2026-11-01",
        amount="5000.00",
        tx_type="income",
        category_id=categories["Salary"],
        note="Monthly salary",
    )
    assert salary.id is not None
    assert salary.amount == 500000
    assert salary.type == "income"

    groceries = tx_service.add_transaction(
        date="2026-11-05",
        amount=12550,
        tx_type="expense",
        category_id=categories["Groceries"],
        note="Kaufland",
        amount_is_minor=True,
    )
    assert groceries.id is not None
    assert groceries.amount == 12550

    summary = tx_service.get_summary()
    assert summary == {"income": 500000, "expense": 12550, "balance": 487450}

    updated = tx_service.update_transaction(
        transaction_id=groceries.id,
        date="2026-11-06",
        amount="150.00",
        tx_type="expense",
        category_id=None,
        note="Kaufland updated",
    )
    assert updated.amount == 15000
    assert updated.date == "2026-11-06"
    assert updated.category_id is None
    assert updated.note == "Kaufland updated"

    updated_minor = tx_service.update_transaction(
        transaction_id=groceries.id,
        date="2026-11-06",
        amount=20000,
        tx_type="expense",
        category_id=categories["Groceries"],
        note="Minor update",
        amount_is_minor=True,
    )
    assert updated_minor.amount == 20000

    tx_service.delete_transaction(groceries.id)
    assert len(tx_service.list_transactions()) == 1

    with pytest.raises(ValueError, match="does not exist"):
        tx_service.get_transaction(groceries.id)

    with pytest.raises(ValueError, match="does not exist"):
        tx_service.delete_transaction(groceries.id)


def test_transaction_validation_errors(temp_db_path: Path) -> None:
    cat_repo = CategoryRepository(temp_db_path)
    CategoryService(cat_repo)
    tx_repo = TransactionRepository(temp_db_path)
    tx_service = TransactionService(tx_repo, category_repo=cat_repo)

    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        tx_service.add_transaction("14-11-2026", "10.00", "expense", None)

    with pytest.raises(ValueError, match="'income' or 'expense'"):
        tx_service.add_transaction("2026-11-14", "10.00", "transfer", None)

    with pytest.raises(ValueError, match="Category with id 9999 does not exist"):
        tx_service.add_transaction("2026-11-14", "10.00", "expense", 9999)

    with pytest.raises(ValueError, match="greater than zero"):
        tx_service.add_transaction("2026-11-14", 0, "expense", None, amount_is_minor=True)

    tx = tx_service.add_transaction("2026-11-14", "25.00", "expense", None)
    assert tx.id is not None

    with pytest.raises(ValueError, match="greater than zero"):
        tx_service.update_transaction(
            tx.id, "2026-11-14", -10, "expense", None, amount_is_minor=True
        )

    with patch.object(tx_repo, "update", return_value=None):
        with pytest.raises(ValueError, match="does not exist"):
            tx_service.update_transaction(tx.id, "2026-11-14", "30.00", "expense", None)


def test_dashboard_chart_aggregations(temp_db_path: Path) -> None:
    cat_repo = CategoryRepository(temp_db_path)
    cat_service = CategoryService(cat_repo)
    cats = {c.name: c.id for c in cat_service.list_categories()}

    tx_service = TransactionService(TransactionRepository(temp_db_path), category_repo=cat_repo)

    tx_service.add_transaction("2026-10-01", "4000.00", "income", cats["Salary"])
    tx_service.add_transaction("2026-10-10", "1500.00", "expense", cats["Rent"])
    tx_service.add_transaction("2026-10-15", "300.00", "expense", cats["Groceries"])
    tx_service.add_transaction("2026-11-01", "4200.00", "income", cats["Salary"])
    tx_service.add_transaction("2026-11-05", "400.00", "expense", cats["Groceries"])
    tx_service.add_transaction("2026-11-08", "100.00", "expense", None)

    assert tx_service.get_available_months() == ["2026-11", "2026-10"]

    all_cat_spending = tx_service.get_spending_by_category()
    assert all_cat_spending == {
        "Rent": 150000,
        "Groceries": 70000,
        "Uncategorized": 10000,
    }

    nov_cat_spending = tx_service.get_spending_by_category(month="2026-11")
    assert nov_cat_spending == {
        "Groceries": 40000,
        "Uncategorized": 10000,
    }

    monthly_series = tx_service.get_monthly_income_vs_expense()
    assert monthly_series == [
        {"month": "2026-10", "income": 400000, "expense": 180000},
        {"month": "2026-11", "income": 420000, "expense": 50000},
    ]

    balance_series = tx_service.get_balance_over_time()
    assert balance_series == [
        ("2026-10-01", 400000),
        ("2026-10-10", 250000),
        ("2026-10-15", 220000),
        ("2026-11-01", 640000),
        ("2026-11-05", 600000),
        ("2026-11-08", 590000),
    ]


def test_search_and_filter_transactions(temp_db_path: Path) -> None:
    cat_repo = CategoryRepository(temp_db_path)
    cat_service = CategoryService(cat_repo)
    cats = {c.name: c.id for c in cat_service.list_categories()}

    tx_service = TransactionService(TransactionRepository(temp_db_path), category_repo=cat_repo)
    assert tx_service.search_transactions() == []

    tx_service.add_transaction(
        "2026-10-02", "120.00", "expense", cats["Groceries"], note="Kaufland"
    )
    tx_service.add_transaction(
        "2026-11-05", "85.00", "expense", cats["Groceries"], note="Lidl shop"
    )
    tx_service.add_transaction("2026-11-12", "55.00", "expense", cats["Dining"], note="Pizza Hut")
    tx_service.add_transaction(
        "2026-12-01", "5000.00", "income", cats["Salary"], note="Monthly pay"
    )

    assert len(tx_service.search_transactions(start_date="   ", end_date="", text="   ")) == 4

    by_date = tx_service.search_transactions(start_date="2026-11-01", end_date="2026-11-30")
    assert [t.note for t in by_date] == ["Pizza Hut", "Lidl shop"]

    by_category = tx_service.search_transactions(category_id=cats["Groceries"])
    assert [t.note for t in by_category] == ["Lidl shop", "Kaufland"]

    by_note = tx_service.search_transactions(text="kauf")
    assert [t.note for t in by_note] == ["Kaufland"]

    by_cat_text = tx_service.search_transactions(text="DINING")
    assert [t.note for t in by_cat_text] == ["Pizza Hut"]

    combined = tx_service.search_transactions(
        start_date="2026-11-01",
        end_date="2026-12-31",
        category_id=cats["Groceries"],
        text="lidl",
    )
    assert len(combined) == 1
    assert combined[0].note == "Lidl shop"


def test_search_transactions_validation_errors(temp_db_path: Path) -> None:
    tx_service = TransactionService(TransactionRepository(temp_db_path))

    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        tx_service.search_transactions(start_date="12-12-2026")

    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        tx_service.search_transactions(end_date="invalid")

    with pytest.raises(ValueError, match="Start date cannot be after end date"):
        tx_service.search_transactions(start_date="2026-12-10", end_date="2026-11-01")


def test_attachment_copy_relative_path_and_open(temp_db_path: Path, tmp_path: Path) -> None:
    attachments_dir = tmp_path / "profile" / "attachments"
    tx_service = TransactionService(
        TransactionRepository(temp_db_path),
        attachments_dir=attachments_dir,
    )

    external_file = tmp_path / "receipt.txt"
    external_file.write_text("Kaufland total 85.50 RON", encoding="utf-8")

    rel1 = tx_service.save_attachment(external_file)
    rel2 = tx_service.save_attachment(external_file)
    assert rel1 != rel2
    assert rel1.endswith("_receipt.txt")
    assert not Path(rel1).is_absolute()

    external_file.unlink()

    tx = tx_service.add_transaction(
        date="2026-12-12",
        amount="85.50",
        tx_type="expense",
        category_id=None,
        note="Groceries receipt",
        attachment_path=rel1,
    )
    assert tx.attachment_path == rel1

    resolved = tx_service.resolve_attachment_path(rel1)
    assert resolved == (attachments_dir / rel1).resolve()
    assert resolved.read_text(encoding="utf-8") == "Kaufland total 85.50 RON"

    with (
        patch("spendwise.services.transaction_service.sys.platform", "win32"),
        patch("spendwise.services.transaction_service.os.startfile", create=True) as mock_start,
    ):
        assert tx_service.open_attachment(rel1) == resolved
        mock_start.assert_called_once_with(resolved)

    with (
        patch("spendwise.services.transaction_service.sys.platform", "darwin"),
        patch("spendwise.services.transaction_service.subprocess.Popen") as mock_popen,
    ):
        tx_service.open_attachment(rel1)
        mock_popen.assert_called_once_with(["open", str(resolved)])

    with (
        patch("spendwise.services.transaction_service.sys.platform", "linux"),
        patch("spendwise.services.transaction_service.subprocess.Popen") as mock_popen,
    ):
        tx_service.open_attachment(rel1)
        mock_popen.assert_called_once_with(["xdg-open", str(resolved)])


def test_attachment_validation_errors(temp_db_path: Path, tmp_path: Path) -> None:
    no_dir_service = TransactionService(TransactionRepository(temp_db_path))
    sample = tmp_path / "sample.txt"
    sample.write_text("data", encoding="utf-8")

    with pytest.raises(ValueError, match="not configured"):
        no_dir_service.save_attachment(sample)

    with pytest.raises(ValueError, match="not configured"):
        no_dir_service.resolve_attachment_path("receipt.txt")

    attachments_dir = tmp_path / "attachments"
    tx_service = TransactionService(
        TransactionRepository(temp_db_path),
        attachments_dir=attachments_dir,
    )

    with pytest.raises(ValueError, match="does not exist"):
        tx_service.save_attachment(tmp_path / "missing.pdf")

    with pytest.raises(ValueError, match="cannot be empty"):
        tx_service.resolve_attachment_path("   ")

    with pytest.raises(ValueError, match="Invalid attachment path"):
        tx_service.resolve_attachment_path("../sample.txt")

    with pytest.raises(ValueError, match="not found"):
        tx_service.resolve_attachment_path("does_not_exist.pdf")


def test_category_suggestion_and_learning_in_transaction_service(temp_db_path: Path) -> None:
    cat_repo = CategoryRepository(temp_db_path)
    cat_service = CategoryService(cat_repo)
    cats = {c.name: c.id for c in cat_service.list_categories() if c.id is not None}

    no_pred_service = TransactionService(
        TransactionRepository(temp_db_path), category_repo=cat_repo
    )
    assert no_pred_service.suggest_category("Kaufland") is None

    mock_predictor = MagicMock()
    mock_predictor.suggest.return_value = ("groceries", 0.85)
    tx_service = TransactionService(
        TransactionRepository(temp_db_path),
        category_repo=cat_repo,
        category_predictor=mock_predictor,
    )

    assert tx_service.suggest_category("   ") is None
    assert tx_service.suggest_category("Kaufland 85 RON") == ("Groceries", 0.85)

    mock_predictor.suggest.return_value = None
    assert tx_service.suggest_category("Unknown text") is None

    mock_predictor.suggest.return_value = ("DeletedCategory", 0.9)
    assert tx_service.suggest_category("Something") is None

    tx = tx_service.add_transaction(
        date="2026-12-20",
        amount="85.00",
        tx_type="expense",
        category_id=cats["Groceries"],
        note="Kaufland weekly",
    )
    assert tx.id is not None
    mock_predictor.learn.assert_called_once_with("Kaufland weekly", "Groceries")

    tx_service.update_transaction(
        transaction_id=tx.id,
        date="2026-12-20",
        amount="85.00",
        tx_type="expense",
        category_id=cats["Dining"],
        note="Kaufland bistro",
    )
    assert mock_predictor.learn.call_count == 2
    mock_predictor.learn.assert_called_with("Kaufland bistro", "Dining")

    tx_service.learn_category("   ", cats["Dining"])
    assert mock_predictor.learn.call_count == 2

    no_cat_repo_service = TransactionService(
        TransactionRepository(temp_db_path),
        category_predictor=mock_predictor,
    )
    no_cat_repo_service.learn_category("Note", cats["Dining"])
    assert mock_predictor.learn.call_count == 2
