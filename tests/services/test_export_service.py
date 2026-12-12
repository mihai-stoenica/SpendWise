import csv
from pathlib import Path

import pytest

from spendwise.repositories.category_repo import CategoryRepository
from spendwise.repositories.transaction_repo import TransactionRepository
from spendwise.services.category_service import CategoryService
from spendwise.services.export_service import CSV_COLUMNS, ExportService
from spendwise.services.transaction_service import TransactionService


def test_export_empty_transactions_writes_header_only(temp_db_path: Path, tmp_path: Path) -> None:
    tx_repo = TransactionRepository(temp_db_path)
    export_service = ExportService(tx_repo)

    out_file = tmp_path / "exports" / "empty.csv"
    count = export_service.export_to_csv(out_file)

    assert count == 0
    assert out_file.is_file()
    with out_file.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows == [CSV_COLUMNS]


def test_export_all_and_filtered_period_csv(temp_db_path: Path, tmp_path: Path) -> None:
    cat_repo = CategoryRepository(temp_db_path)
    tx_repo = TransactionRepository(temp_db_path)
    cat_service = CategoryService(cat_repo)
    cats = {c.name: c.id for c in cat_service.list_categories()}

    tx_service = TransactionService(tx_repo, category_repo=cat_repo)
    tx_service.add_transaction("2026-10-01", "5000.00", "income", cats["Salary"], note="Salariu")
    tx_service.add_transaction(
        "2026-11-10",
        "85.50",
        "expense",
        cats["Groceries"],
        note="Pâine și lapte",
        attachment_path="receipt_1.jpg",
    )
    tx_service.add_transaction("2026-12-05", "40.00", "expense", None, note="Misc")

    export_service = ExportService(tx_repo, category_repo=cat_repo)

    all_csv = tmp_path / "all.csv"
    assert export_service.export_to_csv(all_csv) == 3

    with all_csv.open("r", encoding="utf-8", newline="") as handle:
        all_rows = list(csv.DictReader(handle))

    assert len(all_rows) == 3
    assert all_rows[0] == {
        "date": "2026-12-05",
        "type": "expense",
        "category": "Uncategorized",
        "amount": "40.00",
        "note": "Misc",
        "attachment": "",
    }
    assert all_rows[1] == {
        "date": "2026-11-10",
        "type": "expense",
        "category": "Groceries",
        "amount": "85.50",
        "note": "Pâine și lapte",
        "attachment": "receipt_1.jpg",
    }

    period_csv = tmp_path / "period.csv"
    count = export_service.export_to_csv(
        period_csv,
        start_date="2026-11-01",
        end_date="2026-11-30",
    )
    assert count == 1
    with period_csv.open("r", encoding="utf-8", newline="") as handle:
        period_rows = list(csv.DictReader(handle))
    assert len(period_rows) == 1
    assert period_rows[0]["date"] == "2026-11-10"


def test_export_blank_and_invalid_dates(temp_db_path: Path) -> None:
    tx_repo = TransactionRepository(temp_db_path)
    export_service = ExportService(tx_repo)

    df = export_service.build_dataframe(start_date="   ", end_date="")
    assert list(df.columns) == CSV_COLUMNS
    assert len(df) == 0

    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        export_service.build_dataframe(start_date="12-12-2026")

    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        export_service.build_dataframe(end_date="not-a-date")

    with pytest.raises(ValueError, match="Start date cannot be after end date"):
        export_service.build_dataframe(start_date="2026-12-10", end_date="2026-11-01")
