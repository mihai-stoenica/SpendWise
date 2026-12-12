import sqlite3
from pathlib import Path

from spendwise.models import Transaction
from spendwise.repositories.db import get_connection


class TransactionRepository:
    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    @property
    def db_path(self) -> Path:
        return self._db_path

    def _row_to_transaction(self, row: sqlite3.Row) -> Transaction:
        return Transaction(
            id=row["id"],
            date=row["date"],
            amount=row["amount"],
            type=row["type"],
            category_id=row["category_id"],
            note=row["note"] or "",
            attachment_path=row["attachment_path"],
            created_at=row["created_at"],
        )

    def list_all(self) -> list[Transaction]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                "SELECT id, date, amount, type, category_id, note, attachment_path, created_at "
                "FROM transactions ORDER BY date DESC, id DESC;"
            ).fetchall()
        return [self._row_to_transaction(row) for row in rows]

    def search(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        category_id: int | None = None,
        text: str | None = None,
    ) -> list[Transaction]:
        clauses: list[str] = []
        params: list[str | int] = []

        if start_date is not None:
            clauses.append("t.date >= ?")
            params.append(start_date)
        if end_date is not None:
            clauses.append("t.date <= ?")
            params.append(end_date)
        if category_id is not None:
            clauses.append("t.category_id = ?")
            params.append(category_id)
        if text is not None:
            pattern = f"%{text.lower()}%"
            clauses.append(
                "(LOWER(COALESCE(t.note, '')) LIKE ? OR LOWER(COALESCE(c.name, '')) LIKE ?)"
            )
            params.extend([pattern, pattern])

        where_sql = f"WHERE {' AND '.join(clauses)} " if clauses else ""
        query = (
            "SELECT t.id, t.date, t.amount, t.type, t.category_id, t.note, "
            "t.attachment_path, t.created_at "
            "FROM transactions t "
            "LEFT JOIN categories c ON c.id = t.category_id "
            f"{where_sql}"
            "ORDER BY t.date DESC, t.id DESC;"
        )
        with get_connection(self._db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_transaction(row) for row in rows]

    def get_by_id(self, transaction_id: int) -> Transaction | None:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT id, date, amount, type, category_id, note, attachment_path, created_at "
                "FROM transactions WHERE id = ?;",
                (transaction_id,),
            ).fetchone()
        return self._row_to_transaction(row) if row else None

    def add(
        self,
        date: str,
        amount: int,
        tx_type: str,
        category_id: int | None,
        note: str = "",
        attachment_path: str | None = None,
    ) -> Transaction:
        with get_connection(self._db_path) as conn:
            cursor = conn.execute(
                "INSERT INTO transactions (date, amount, type, category_id, note, attachment_path) "
                "VALUES (?, ?, ?, ?, ?, ?);",
                (date, amount, tx_type, category_id, note, attachment_path),
            )
            new_id = cursor.lastrowid
            row = conn.execute(
                "SELECT id, date, amount, type, category_id, note, attachment_path, created_at "
                "FROM transactions WHERE id = ?;",
                (new_id,),
            ).fetchone()
        return self._row_to_transaction(row)

    def update(
        self,
        transaction_id: int,
        date: str,
        amount: int,
        tx_type: str,
        category_id: int | None,
        note: str = "",
        attachment_path: str | None = None,
    ) -> Transaction | None:
        with get_connection(self._db_path) as conn:
            cursor = conn.execute(
                "UPDATE transactions "
                "SET date = ?, amount = ?, type = ?, category_id = ?, "
                "note = ?, attachment_path = ? "
                "WHERE id = ?;",
                (date, amount, tx_type, category_id, note, attachment_path, transaction_id),
            )
            if cursor.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT id, date, amount, type, category_id, note, attachment_path, created_at "
                "FROM transactions WHERE id = ?;",
                (transaction_id,),
            ).fetchone()
        return self._row_to_transaction(row)

    def delete(self, transaction_id: int) -> bool:
        with get_connection(self._db_path) as conn:
            cursor = conn.execute(
                "DELETE FROM transactions WHERE id = ?;",
                (transaction_id,),
            )
            return cursor.rowcount > 0
