
from pathlib import Path

from app.database.connection import (
    DATABASE_PATH,
    get_connection,
)


def initialize_database(
    database_path: Path = DATABASE_PATH,
) -> None:
    """Initialize database tables, constraints and indexes."""

    with get_connection(database_path) as connection:

        # Recurring financial transactions
        connection.execute("""
            CREATE TABLE IF NOT EXISTS recurring_transactions (
                id INTEGER PRIMARY KEY,

                description TEXT NOT NULL
                    CHECK (length(trim(description)) > 0),

                category TEXT NOT NULL
                    CHECK (length(trim(category)) > 0),

                type TEXT NOT NULL
                    CHECK (type IN ('income', 'expense')),

                amount_cents INTEGER NOT NULL
                    CHECK (amount_cents > 0),

                due_day INTEGER NOT NULL
                    CHECK (due_day BETWEEN 1 AND 31),

                start_date TEXT NOT NULL
                    CHECK (
                        length(start_date) = 10
                        AND start_date >= '0001-01-01'
                        AND date(start_date, '+0 days') IS start_date
                    ),

                end_date TEXT
                    CHECK (
                        end_date IS NULL
                        OR (
                            length(end_date) = 10
                            AND date(end_date, '+0 days') IS end_date
                            AND end_date >= start_date
                        )
                    ),

                active INTEGER NOT NULL DEFAULT 1
                    CHECK (active IN (0, 1))
            ) STRICT;
        """)

        # Individual financial transactions
        connection.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY,

                description TEXT NOT NULL
                    CHECK (length(trim(description)) > 0),

                category TEXT NOT NULL
                    CHECK (length(trim(category)) > 0),

                type TEXT NOT NULL
                    CHECK (type IN ('income', 'expense')),

                amount_cents INTEGER NOT NULL
                    CHECK (amount_cents > 0),

                due_date TEXT NOT NULL
                    CHECK (
                        length(due_date) = 10
                        AND due_date >= '0001-01-01'
                        AND date(due_date, '+0 days') IS due_date
                    ),

                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (
                        status IN (
                            'pending',
                            'settled',
                            'cancelled'
                        )
                    ),

                settlement_date TEXT
                    CHECK (
                        settlement_date IS NULL
                        OR (
                            length(settlement_date) = 10
                            AND settlement_date >= '0001-01-01'
                            AND date(
                                settlement_date, '+0 days'
                            ) IS settlement_date
                        )
                    ),

                recurring_transaction_id INTEGER,

                occurrence_month TEXT
                    CHECK (
                        occurrence_month IS NULL
                        OR (
                            length(occurrence_month) = 10
                            AND occurrence_month >= '0001-01-01'
                            AND date(
                                occurrence_month, '+0 days'
                            ) IS occurrence_month
                            AND substr(occurrence_month, 9, 2) = '01'
                        )
                    ),

                CHECK (
                    (
                        status = 'settled'
                        AND settlement_date IS NOT NULL
                    )
                    OR (
                        status IN ('pending', 'cancelled')
                        AND settlement_date IS NULL
                    )
                ),

                CHECK (
                    (
                        recurring_transaction_id IS NULL
                        AND occurrence_month IS NULL
                    )
                    OR (
                        recurring_transaction_id IS NOT NULL
                        AND occurrence_month IS NOT NULL
                    )
                ),

                FOREIGN KEY (recurring_transaction_id)
                    REFERENCES recurring_transactions(id)
                    ON DELETE RESTRICT,

                UNIQUE (
                    recurring_transaction_id,
                    occurrence_month
                )
            ) STRICT;
        """)

        # Indexes for financial queries
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_transactions_due_date
            ON transactions (due_date);
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_transactions_settlement_date
            ON transactions (settlement_date);
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_transactions_status_type_due
            ON transactions (status, type, due_date);
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_transactions_category
            ON transactions (category);
        """)
