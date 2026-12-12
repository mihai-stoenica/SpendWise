import re
from dataclasses import dataclass
from decimal import Decimal

from spendwise.models import Budget
from spendwise.repositories.budget_repo import BudgetRepository
from spendwise.repositories.category_repo import CategoryRepository
from spendwise.repositories.transaction_repo import TransactionRepository
from spendwise.services.transaction_service import parse_amount_to_minor

MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


@dataclass(frozen=True)
class BudgetProgress:
    budget: Budget
    category_name: str
    spent: int
    monthly_amount: int
    ratio: float


class BudgetService:
    def __init__(
        self,
        repo: BudgetRepository,
        category_repo: CategoryRepository | None = None,
        transaction_repo: TransactionRepository | None = None,
    ) -> None:
        self._repo = repo
        self._category_repo = category_repo
        self._transaction_repo = transaction_repo

    def _validate_month(self, month: str) -> str:
        cleaned = month.strip()
        if not MONTH_PATTERN.match(cleaned):
            raise ValueError("Month must be in YYYY-MM format.")
        return cleaned

    def _validate_category(self, category_id: int) -> None:
        if self._category_repo is not None and self._category_repo.get_by_id(category_id) is None:
            raise ValueError(f"Category with id {category_id} does not exist.")

    def list_budgets(self) -> list[Budget]:
        return self._repo.list_all()

    def get_budget(self, category_id: int) -> Budget | None:
        return self._repo.get_by_category(category_id)

    def set_budget(
        self,
        category_id: int,
        monthly_amount: str | int | float | Decimal,
        amount_is_minor: bool = False,
    ) -> Budget:
        self._validate_category(category_id)
        if amount_is_minor:
            if (
                not isinstance(monthly_amount, int)
                or isinstance(monthly_amount, bool)
                or monthly_amount <= 0
            ):
                raise ValueError("Budget amount must be greater than zero.")
            minor_amount = monthly_amount
        else:
            minor_amount = parse_amount_to_minor(monthly_amount)

        return self._repo.upsert(category_id=category_id, monthly_amount=minor_amount)

    def delete_budget(self, category_id: int) -> None:
        if not self._repo.delete_by_category(category_id):
            raise ValueError(f"No budget found for category id {category_id}.")

    def get_month_spending_for_category(self, category_id: int, month: str) -> int:
        valid_month = self._validate_month(month)
        if self._transaction_repo is None:
            return 0
        return sum(
            tx.amount
            for tx in self._transaction_repo.list_all()
            if tx.type == "expense"
            and tx.category_id == category_id
            and tx.date.startswith(valid_month)
        )

    def get_budget_progress(self, month: str) -> list[BudgetProgress]:
        valid_month = self._validate_month(month)
        budgets = self._repo.list_all()
        if not budgets:
            return []

        cat_names: dict[int, str] = {}
        if self._category_repo is not None:
            cat_names = {c.id: c.name for c in self._category_repo.list_all() if c.id is not None}

        spent_by_cat: dict[int, int] = {}
        if self._transaction_repo is not None:
            for tx in self._transaction_repo.list_all():
                if (
                    tx.type == "expense"
                    and tx.category_id is not None
                    and tx.date.startswith(valid_month)
                ):
                    spent_by_cat[tx.category_id] = spent_by_cat.get(tx.category_id, 0) + tx.amount

        items: list[BudgetProgress] = []
        for budget in budgets:
            spent = spent_by_cat.get(budget.category_id, 0)
            ratio = spent / budget.monthly_amount
            name = cat_names.get(budget.category_id, f"Category #{budget.category_id}")
            items.append(
                BudgetProgress(
                    budget=budget,
                    category_name=name,
                    spent=spent,
                    monthly_amount=budget.monthly_amount,
                    ratio=ratio,
                )
            )
        return sorted(items, key=lambda item: item.category_name.lower())
