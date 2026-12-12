import sqlite3
from pathlib import Path

from spendwise.models import Budget
from spendwise.repositories.db import get_connection


class BudgetRepository:
    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    @property
    def db_path(self) -> Path:
        return self._db_path

    def _row_to_budget(self, row: sqlite3.Row) -> Budget:
        return Budget(
            id=row["id"],
            category_id=row["category_id"],
            monthly_amount=row["monthly_amount"],
        )

    def list_all(self) -> list[Budget]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                "SELECT id, category_id, monthly_amount FROM budgets ORDER BY category_id ASC;"
            ).fetchall()
        return [self._row_to_budget(row) for row in rows]

    def get_by_category(self, category_id: int) -> Budget | None:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT id, category_id, monthly_amount FROM budgets WHERE category_id = ?;",
                (category_id,),
            ).fetchone()
        return self._row_to_budget(row) if row else None

    def upsert(self, category_id: int, monthly_amount: int) -> Budget:
        with get_connection(self._db_path) as conn:
            conn.execute(
                "INSERT INTO budgets (category_id, monthly_amount) VALUES (?, ?) "
                "ON CONFLICT(category_id) DO UPDATE SET monthly_amount = excluded.monthly_amount;",
                (category_id, monthly_amount),
            )
            row = conn.execute(
                "SELECT id, category_id, monthly_amount FROM budgets WHERE category_id = ?;",
                (category_id,),
            ).fetchone()
        return self._row_to_budget(row)

    def delete_by_category(self, category_id: int) -> bool:
        with get_connection(self._db_path) as conn:
            cursor = conn.execute(
                "DELETE FROM budgets WHERE category_id = ?;",
                (category_id,),
            )
            return cursor.rowcount > 0
