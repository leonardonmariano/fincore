
import sqlite3

from datetime import date

from app.schemas.recurring import (
    RecurringTransactionCreate,
    RecurringTransactionUpdate,
)


class RecurringRepository:
    """Manage recurring transaction persistence."""

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def create(
        self,
        data: RecurringTransactionCreate,
    ) -> sqlite3.Row:

        row = self.connection.execute("""
            INSERT INTO recurring_transactions (
                description,
                category,
                type,
                amount_cents,
                due_day,
                start_date,
                end_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            RETURNING *
        """, (
            data.description,
            data.category,
            data.type,
            data.amount_cents,
            data.due_day,
            data.start_date.isoformat(),
            (
                data.end_date.isoformat()
                if data.end_date is not None
                else None
            ),
        )).fetchone()

        if row is None:
            raise RuntimeError(
                "Failed to create recurring transaction."
            )

        return row

    def find_all(self) -> list[sqlite3.Row]:
        """Retrieve all recurring transactions."""

        return self.connection.execute("""
            SELECT *
            FROM recurring_transactions
            ORDER BY id ASC
        """).fetchall()

    def find_by_id(
        self,
        recurring_id: int,
    ) -> sqlite3.Row | None:

        return self.connection.execute("""
            SELECT *
            FROM recurring_transactions
            WHERE id = ?
        """, (recurring_id,)).fetchone()

    def find_active(self) -> list[sqlite3.Row]:
        """Retrieve active recurring transactions."""

        return self.connection.execute("""
            SELECT *
            FROM recurring_transactions
            WHERE active = ?
            ORDER BY id ASC
        """, (1,)).fetchall()

    def update(
        self,
        recurring_id: int,
        data: RecurringTransactionUpdate,
    ) -> sqlite3.Row | None:

        return self.connection.execute("""
            UPDATE recurring_transactions
            SET
                description = ?,
                category = ?,
                type = ?,
                amount_cents = ?,
                due_day = ?,
                start_date = ?,
                end_date = ?,
                active = ?
            WHERE id = ?
            RETURNING *
        """, (
            data.description,
            data.category,
            data.type,
            data.amount_cents,
            data.due_day,
            data.start_date.isoformat(),
            (
                data.end_date.isoformat()
                if data.end_date is not None
                else None
            ),
            int(data.active),
            recurring_id,
        )).fetchone()

    def deactivate(
        self,
        recurring_id: int,
    ) -> sqlite3.Row | None:

        return self.connection.execute("""
            UPDATE recurring_transactions
            SET active = 0
            WHERE id = ?
            RETURNING *
        """, (recurring_id,)).fetchone()

    def reserve_write(self) -> None:
        """Acquire the write lock before reading recurring rules."""

        # Acquire SQLite's write lock without changing any rows.
        # The connection already has an open transaction.
        self.connection.execute("""
            UPDATE recurring_transactions
            SET active = active
            WHERE 0
        """)

    def create_occurrence(
        self,
        recurring: sqlite3.Row,
        due_date: date,
        occurrence_month: date,
    ) -> sqlite3.Row | None:
        """Insert a recurring occurrence without creating duplicates."""

        return self.connection.execute("""
            INSERT INTO transactions (
                description,
                category,
                type,
                amount_cents,
                due_date,
                recurring_transaction_id,
                occurrence_month
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (
                recurring_transaction_id,
                occurrence_month
            )
            DO NOTHING
            RETURNING *
        """, (
            recurring["description"],
            recurring["category"],
            recurring["type"],
            recurring["amount_cents"],
            due_date.isoformat(),
            recurring["id"],
            occurrence_month.isoformat(),
        )).fetchone()
