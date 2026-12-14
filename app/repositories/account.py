
import sqlite3
from datetime import date


class AccountRepository:
    """Manage payable and receivable account persistence."""

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def find_payable(self) -> list[sqlite3.Row]:
        """Retrieve pending expense accounts."""

        return self.connection.execute("""
            SELECT *
            FROM transactions
            WHERE type = ?
              AND status = ?
            ORDER BY due_date ASC, id ASC
        """, ("expense", "pending")).fetchall()

    def find_receivable(self) -> list[sqlite3.Row]:
        """Retrieve pending income accounts."""

        return self.connection.execute("""
            SELECT *
            FROM transactions
            WHERE type = ?
              AND status = ?
            ORDER BY due_date ASC, id ASC
        """, ("income", "pending")).fetchall()

    def find_overdue(
        self,
        reference_date: date,
    ) -> list[sqlite3.Row]:
        """Retrieve overdue pending accounts."""

        return self.connection.execute("""
            SELECT *
            FROM transactions
            WHERE status = ?
              AND due_date < ?
            ORDER BY due_date ASC, id ASC
        """, (
            "pending",
            reference_date.isoformat(),
        )).fetchall()

    def find_settled(self) -> list[sqlite3.Row]:
        """Retrieve settled financial accounts."""

        return self.connection.execute("""
            SELECT *
            FROM transactions
            WHERE status = ?
            ORDER BY settlement_date ASC, id ASC
        """, ("settled",)).fetchall()

    def find_by_id(
        self,
        transaction_id: int,
    ) -> sqlite3.Row | None:
        """Retrieve an account by its identifier."""

        return self.connection.execute("""
            SELECT *
            FROM transactions
            WHERE id = ?
        """, (transaction_id,)).fetchone()

    def settle(
        self,
        transaction_id: int,
        settlement_date: date,
    ) -> sqlite3.Row | None:
        """Atomically settle a pending account."""

        return self.connection.execute("""
            UPDATE transactions
            SET
                status = 'settled',
                settlement_date = ?
            WHERE id = ?
              AND status = 'pending'
            RETURNING *
        """, (
            settlement_date.isoformat(),
            transaction_id,
        )).fetchone()

    def cancel(
        self,
        transaction_id: int,
    ) -> sqlite3.Row | None:
        """Atomically cancel a pending account."""

        return self.connection.execute("""
            UPDATE transactions
            SET
                status = 'cancelled',
                settlement_date = NULL
            WHERE id = ?
              AND status = 'pending'
            RETURNING *
        """, (transaction_id,)).fetchone()
