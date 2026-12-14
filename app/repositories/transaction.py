
import sqlite3

from app.schemas.transaction import (
    TransactionCreate,
    TransactionUpdate,
)


class TransactionRepository:
    """Manage financial transaction persistence."""

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def create(
        self,
        data: TransactionCreate,
    ) -> sqlite3.Row:
        """Insert a financial transaction."""

        cursor = self.connection.execute("""
            INSERT INTO transactions (
                description,
                category,
                type,
                amount_cents,
                due_date
            )
            VALUES (?, ?, ?, ?, ?)
            RETURNING *
        """, (
            data.description,
            data.category,
            data.type,
            data.amount_cents,
            data.due_date.isoformat(),
        ))

        transaction = cursor.fetchone()

        if transaction is None:
            raise RuntimeError(
                "Failed to retrieve inserted transaction."
            )

        return transaction

    def find_all(self) -> list[sqlite3.Row]:
        """Retrieve all financial transactions."""

        return self.connection.execute("""
            SELECT *
            FROM transactions
            ORDER BY due_date ASC, id ASC
        """).fetchall()

    def find_by_id(
        self,
        transaction_id: int,
    ) -> sqlite3.Row | None:
        """Retrieve a transaction by its identifier."""

        return self.connection.execute("""
            SELECT *
            FROM transactions
            WHERE id = ?
        """, (transaction_id,)).fetchone()

    def update(
        self,
        transaction_id: int,
        data: TransactionUpdate,
    ) -> sqlite3.Row | None:
        """Atomically update a pending transaction."""

        return self.connection.execute("""
            UPDATE transactions
            SET
                description = ?,
                category = ?,
                type = ?,
                amount_cents = ?,
                due_date = ?
            WHERE id = ?
              AND status = 'pending'
            RETURNING *
        """, (
            data.description,
            data.category,
            data.type,
            data.amount_cents,
            data.due_date.isoformat(),
            transaction_id,
        )).fetchone()

    def delete(
        self,
        transaction_id: int,
    ) -> bool:
        """Atomically delete a pending, non-recurring transaction."""

        cursor = self.connection.execute("""
            DELETE FROM transactions
            WHERE id = ?
              AND status = 'pending'
              AND recurring_transaction_id IS NULL
        """, (transaction_id,))

        return cursor.rowcount == 1
