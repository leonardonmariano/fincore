
import sqlite3

from datetime import date


class ReportRepository:
    """Select the transactions counted by financial reports."""

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def find_movements(
        self,
        start_date: date,
        end_date: date,
        category: str | None,
    ) -> list[sqlite3.Row]:
        """Return the transactions counted in the period."""

        start = start_date.isoformat()
        end = end_date.isoformat()

        return self.connection.execute("""
            SELECT
                category,
                type,
                status,
                amount_cents
            FROM transactions
            WHERE (
                (
                    status = 'settled'
                    AND settlement_date BETWEEN ? AND ?
                )
                OR
                (
                    status = 'pending'
                    AND due_date BETWEEN ? AND ?
                )
            )
            AND (
                ? IS NULL
                OR category = ?
            )
            ORDER BY
                category ASC,
                id ASC
        """, (
            start,
            end,
            start,
            end,
            category,
            category,
        )).fetchall()
