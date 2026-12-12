from datetime import date as dt_date
from pathlib import Path

import pandas as pd

from spendwise.repositories.category_repo import CategoryRepository
from spendwise.repositories.transaction_repo import TransactionRepository
from spendwise.services.transaction_service import format_minor_amount

CSV_COLUMNS: list[str] = ["date", "type", "category", "amount", "note", "attachment"]


class ExportService:
    def __init__(
        self,
        transaction_repo: TransactionRepository,
        category_repo: CategoryRepository | None = None,
    ) -> None:
        self._tx_repo = transaction_repo
        self._cat_repo = category_repo

    def _validate_optional_date(self, date_str: str | None) -> str | None:
        if date_str is None:
            return None
        cleaned = date_str.strip()
        if not cleaned:
            return None
        try:
            dt_date.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError("Date must be in YYYY-MM-DD format.") from exc
        return cleaned

    def build_dataframe(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> pd.DataFrame:
        valid_start = self._validate_optional_date(start_date)
        valid_end = self._validate_optional_date(end_date)

        if valid_start is not None and valid_end is not None and valid_start > valid_end:
            raise ValueError("Start date cannot be after end date.")

        cat_names: dict[int, str] = {}
        if self._cat_repo is not None:
            cat_names = {c.id: c.name for c in self._cat_repo.list_all() if c.id is not None}

        rows: list[dict[str, str]] = []
        for tx in self._tx_repo.list_all():
            if valid_start is not None and tx.date < valid_start:
                continue
            if valid_end is not None and tx.date > valid_end:
                continue

            category_name = (
                cat_names.get(tx.category_id, "Uncategorized")
                if tx.category_id is not None
                else "Uncategorized"
            )
            rows.append(
                {
                    "date": tx.date,
                    "type": tx.type,
                    "category": category_name,
                    "amount": format_minor_amount(tx.amount),
                    "note": tx.note,
                    "attachment": tx.attachment_path or "",
                }
            )

        return pd.DataFrame(rows, columns=CSV_COLUMNS)

    def export_to_csv(
        self,
        output_path: Path,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> int:
        df = self.build_dataframe(start_date=start_date, end_date=end_date)
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(target, index=False, encoding="utf-8")
        return len(df)
