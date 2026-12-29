import os
import shutil
import subprocess
import sys
import uuid
from collections import defaultdict
from datetime import date as dt_date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

from spendwise.ml.interfaces import CategoryPredictor
from spendwise.models import Transaction, TransactionType
from spendwise.repositories.category_repo import CategoryRepository
from spendwise.repositories.transaction_repo import TransactionRepository

VALID_TYPES: set[str] = {"income", "expense"}


def parse_amount_to_minor(value: str | int | float | Decimal) -> int:
    if isinstance(value, bool):
        raise ValueError("Amount must be a positive number.")
    text = str(value).strip().replace(",", ".")
    if not text:
        raise ValueError("Amount cannot be empty.")
    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("Invalid amount format.") from exc
    if not dec.is_finite():
        raise ValueError("Invalid amount format.")
    minor = int((dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if minor <= 0:
        raise ValueError("Amount must be greater than zero.")
    return minor


def format_minor_amount(minor_units: int) -> str:
    sign = "-" if minor_units < 0 else ""
    abs_val = abs(minor_units)
    major = abs_val // 100
    cents = abs_val % 100
    return f"{sign}{major}.{cents:02d}"


class TransactionService:
    def __init__(
        self,
        repo: TransactionRepository,
        category_repo: CategoryRepository | None = None,
        attachments_dir: Path | None = None,
        category_predictor: CategoryPredictor | None = None,
    ) -> None:
        self._repo = repo
        self._category_repo = category_repo
        self._attachments_dir = attachments_dir
        self._category_predictor = category_predictor

    def _validate_date(self, date_str: str) -> str:
        cleaned = date_str.strip()
        try:
            dt_date.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError("Date must be in YYYY-MM-DD format.") from exc
        return cleaned

    def _validate_optional_date(self, date_str: str | None) -> str | None:
        if date_str is None:
            return None
        cleaned = date_str.strip()
        if not cleaned:
            return None
        return self._validate_date(cleaned)

    def _validate_type(self, tx_type: str) -> TransactionType:
        cleaned = tx_type.strip().lower()
        if cleaned not in VALID_TYPES:
            raise ValueError("Transaction type must be 'income' or 'expense'.")
        return "income" if cleaned == "income" else "expense"

    def _validate_category(self, category_id: int | None) -> int | None:
        if category_id is None:
            return None
        if self._category_repo is not None and self._category_repo.get_by_id(category_id) is None:
            raise ValueError(f"Category with id {category_id} does not exist.")
        return category_id

    def save_attachment(self, source_path: Path) -> str:
        if self._attachments_dir is None:
            raise ValueError("Attachments directory is not configured.")
        source = Path(source_path)
        if not source.is_file():
            raise ValueError("Selected attachment file does not exist.")

        self._attachments_dir.mkdir(parents=True, exist_ok=True)
        relative_name = f"{uuid.uuid4().hex}_{source.name}"
        shutil.copy2(source, self._attachments_dir / relative_name)
        return relative_name

    def resolve_attachment_path(self, relative_path: str) -> Path:
        if self._attachments_dir is None:
            raise ValueError("Attachments directory is not configured.")
        cleaned = relative_path.strip()
        if not cleaned:
            raise ValueError("Attachment path cannot be empty.")

        base_dir = self._attachments_dir.resolve()
        candidate = (base_dir / cleaned).resolve()
        if base_dir not in candidate.parents:
            raise ValueError("Invalid attachment path.")
        if not candidate.is_file():
            raise ValueError("Attachment file not found.")
        return candidate

    def open_attachment(self, relative_path: str) -> Path:
        resolved = self.resolve_attachment_path(relative_path)
        if sys.platform == "win32":
            os.startfile(resolved)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(resolved)])
        else:
            subprocess.Popen(["xdg-open", str(resolved)])
        return resolved

    def suggest_category(self, text: str) -> tuple[str, float] | None:
        if self._category_predictor is None or not text.strip():
            return None
        suggestion = self._category_predictor.suggest(text)
        if suggestion is None:
            return None
        cat_name, confidence = suggestion
        if self._category_repo is not None:
            existing = self._category_repo.get_by_name(cat_name)
            if existing is None:
                return None
            cat_name = existing.name
        return cat_name, confidence

    def learn_category(self, text: str, category_id: int | None) -> None:
        if self._category_predictor is None or category_id is None or not text.strip():
            return
        if self._category_repo is None:
            return
        cat = self._category_repo.get_by_id(category_id)
        if cat is not None:
            self._category_predictor.learn(text.strip(), cat.name)

    def list_transactions(self) -> list[Transaction]:
        return self._repo.list_all()

    def search_transactions(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        category_id: int | None = None,
        text: str | None = None,
    ) -> list[Transaction]:
        valid_start = self._validate_optional_date(start_date)
        valid_end = self._validate_optional_date(end_date)
        if valid_start is not None and valid_end is not None and valid_start > valid_end:
            raise ValueError("Start date cannot be after end date.")

        cleaned_text = text.strip() if text is not None else None
        if cleaned_text == "":
            cleaned_text = None

        return self._repo.search(
            start_date=valid_start,
            end_date=valid_end,
            category_id=category_id,
            text=cleaned_text,
        )

    def get_transaction(self, transaction_id: int) -> Transaction:
        tx = self._repo.get_by_id(transaction_id)
        if tx is None:
            raise ValueError(f"Transaction with id {transaction_id} does not exist.")
        return tx

    def add_transaction(
        self,
        date: str,
        amount: str | int | float | Decimal,
        tx_type: str,
        category_id: int | None,
        note: str = "",
        attachment_path: str | None = None,
        amount_is_minor: bool = False,
    ) -> Transaction:
        valid_date = self._validate_date(date)
        valid_type = self._validate_type(tx_type)
        valid_category = self._validate_category(category_id)
        if amount_is_minor:
            if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
                raise ValueError("Amount must be greater than zero.")
            minor_amount = amount
        else:
            minor_amount = parse_amount_to_minor(amount)

        created = self._repo.add(
            date=valid_date,
            amount=minor_amount,
            tx_type=valid_type,
            category_id=valid_category,
            note=note.strip(),
            attachment_path=attachment_path,
        )
        if created.note and created.category_id is not None:
            self.learn_category(created.note, created.category_id)
        return created

    def update_transaction(
        self,
        transaction_id: int,
        date: str,
        amount: str | int | float | Decimal,
        tx_type: str,
        category_id: int | None,
        note: str = "",
        attachment_path: str | None = None,
        amount_is_minor: bool = False,
    ) -> Transaction:
        self.get_transaction(transaction_id)
        valid_date = self._validate_date(date)
        valid_type = self._validate_type(tx_type)
        valid_category = self._validate_category(category_id)
        if amount_is_minor:
            if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
                raise ValueError("Amount must be greater than zero.")
            minor_amount = amount
        else:
            minor_amount = parse_amount_to_minor(amount)

        updated = self._repo.update(
            transaction_id=transaction_id,
            date=valid_date,
            amount=minor_amount,
            tx_type=valid_type,
            category_id=valid_category,
            note=note.strip(),
            attachment_path=attachment_path,
        )
        if updated is None:
            raise ValueError(f"Transaction with id {transaction_id} does not exist.")
        if updated.note and updated.category_id is not None:
            self.learn_category(updated.note, updated.category_id)
        return updated

    def delete_transaction(self, transaction_id: int) -> None:
        if not self._repo.delete(transaction_id):
            raise ValueError(f"Transaction with id {transaction_id} does not exist.")

    def get_summary(self) -> dict[str, int]:
        transactions = self._repo.list_all()
        income = sum(t.amount for t in transactions if t.type == "income")
        expense = sum(t.amount for t in transactions if t.type == "expense")
        return {
            "income": income,
            "expense": expense,
            "balance": income - expense,
        }

    def get_available_months(self) -> list[str]:
        months = {t.date[:7] for t in self._repo.list_all() if len(t.date) >= 7}
        return sorted(months, reverse=True)

    def get_spending_by_category(self, month: str | None = None) -> dict[str, int]:
        cat_names: dict[int, str] = {}
        if self._category_repo is not None:
            cat_names = {c.id: c.name for c in self._category_repo.list_all() if c.id is not None}

        totals: dict[str, int] = defaultdict(int)
        for tx in self._repo.list_all():
            if tx.type != "expense":
                continue
            if month is not None and not tx.date.startswith(month):
                continue
            name = (
                cat_names.get(tx.category_id, "Uncategorized")
                if tx.category_id is not None
                else "Uncategorized"
            )
            totals[name] += tx.amount

        return dict(sorted(totals.items(), key=lambda item: item[1], reverse=True))

    def get_monthly_income_vs_expense(self) -> list[dict[str, str | int]]:
        monthly: dict[str, dict[str, int]] = defaultdict(lambda: {"income": 0, "expense": 0})
        for tx in self._repo.list_all():
            month_key = tx.date[:7]
            if tx.type == "income":
                monthly[month_key]["income"] += tx.amount
            else:
                monthly[month_key]["expense"] += tx.amount

        return [
            {
                "month": m,
                "income": monthly[m]["income"],
                "expense": monthly[m]["expense"],
            }
            for m in sorted(monthly.keys())
        ]

    def get_balance_over_time(self) -> list[tuple[str, int]]:
        daily_net: dict[str, int] = defaultdict(int)
        for tx in self._repo.list_all():
            delta = tx.amount if tx.type == "income" else -tx.amount
            daily_net[tx.date] += delta

        running_balance = 0
        series: list[tuple[str, int]] = []
        for day in sorted(daily_net.keys()):
            running_balance += daily_net[day]
            series.append((day, running_balance))
        return series
