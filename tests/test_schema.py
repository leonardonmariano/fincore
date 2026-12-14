
import sqlite3

import pytest

from app.database.connection import get_connection
from app.database.schema import initialize_database


@pytest.fixture
def database_path(tmp_path):
    """Create an isolated database for each test."""
    path = tmp_path / "test_fincore.db"
    initialize_database(path)
    return path


def insert_transaction(connection, **overrides):
    """Insert a sample financial transaction."""
    data = {
        "description": "Office rent",
        "category": "Infrastructure",
        "type": "expense",
        "amount_cents": 150000,
        "due_date": "2027-01-31",
        "status": "pending",
        "settlement_date": None,
        "recurring_transaction_id": None,
        "occurrence_month": None,
    }

    data.update(overrides)

    cursor = connection.execute("""
        INSERT INTO transactions (
            description,
            category,
            type,
            amount_cents,
            due_date,
            status,
            settlement_date,
            recurring_transaction_id,
            occurrence_month
        ) VALUES (
            :description,
            :category,
            :type,
            :amount_cents,
            :due_date,
            :status,
            :settlement_date,
            :recurring_transaction_id,
            :occurrence_month
        )
    """, data)

    return cursor.lastrowid


def insert_recurring_transaction(connection, **overrides):
    """Insert a sample recurring transaction."""
    data = {
        "description": "Monthly rent",
        "category": "Infrastructure",
        "type": "expense",
        "amount_cents": 150000,
        "due_day": 31,
        "start_date": "2027-01-01",
        "end_date": None,
        "active": 1,
    }

    data.update(overrides)

    cursor = connection.execute("""
        INSERT INTO recurring_transactions (
            description,
            category,
            type,
            amount_cents,
            due_day,
            start_date,
            end_date,
            active
        ) VALUES (
            :description,
            :category,
            :type,
            :amount_cents,
            :due_day,
            :start_date,
            :end_date,
            :active
        )
    """, data)

    return cursor.lastrowid


def test_database_tables(database_path):
    with get_connection(database_path) as connection:
        rows = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
        """).fetchall()

        tables = {row["name"] for row in rows}

        assert "transactions" in tables
        assert "recurring_transactions" in tables


def test_database_indexes(database_path):
    with get_connection(database_path) as connection:
        rows = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
        """).fetchall()

        indexes = {row["name"] for row in rows}

        expected = {
            "idx_transactions_category",
            "idx_transactions_due_date",
            "idx_transactions_settlement_date",
            "idx_transactions_status_type_due",
        }

        assert expected.issubset(indexes)


def test_valid_transaction(database_path):
    with get_connection(database_path) as connection:
        transaction_id = insert_transaction(connection)

    with get_connection(database_path) as connection:
        transaction = connection.execute(
            "SELECT * FROM transactions WHERE id = ?",
            (transaction_id,),
        ).fetchone()

        assert transaction is not None
        assert transaction["amount_cents"] == 150000
        assert transaction["status"] == "pending"
        assert transaction["type"] == "expense"


@pytest.mark.parametrize(
    "overrides",
    [
        {"amount_cents": -100},
        {"amount_cents": 0},
        {"amount_cents": 10.5},
        {"description": ""},
        {"description": "   "},
        {"category": ""},
        {"type": "invalid"},
        {"status": "invalid"},
        {"due_date": "2027-02-30"},
        {"due_date": "invalid"},
        {"status": "settled"},
        {"settlement_date": "2027-01-20"},
        {"occurrence_month": "2027-01-01"},
    ],
)
def test_invalid_transaction(database_path, overrides):
    with pytest.raises(sqlite3.IntegrityError):
        with get_connection(database_path) as connection:
            insert_transaction(connection, **overrides)


def test_valid_settled_transaction(database_path):
    with get_connection(database_path) as connection:
        transaction_id = insert_transaction(
            connection,
            status="settled",
            settlement_date="2027-01-20",
        )

        transaction = connection.execute(
            "SELECT * FROM transactions WHERE id = ?",
            (transaction_id,),
        ).fetchone()

        assert transaction["status"] == "settled"
        assert transaction["settlement_date"] == "2027-01-20"


def test_valid_recurring_transaction(database_path):
    with get_connection(database_path) as connection:
        recurring_id = insert_recurring_transaction(connection)

        recurring = connection.execute(
            "SELECT * FROM recurring_transactions WHERE id = ?",
            (recurring_id,),
        ).fetchone()

        assert recurring is not None
        assert recurring["due_day"] == 31
        assert recurring["active"] == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"amount_cents": 0},
        {"amount_cents": -100},
        {"due_day": 0},
        {"due_day": 32},
        {"active": 2},
        {"type": "invalid"},
        {"start_date": "2027-02-30"},
        {"end_date": "2026-12-31"},
    ],
)
def test_invalid_recurring_transaction(database_path, overrides):
    with pytest.raises(sqlite3.IntegrityError):
        with get_connection(database_path) as connection:
            insert_recurring_transaction(connection, **overrides)


def test_invalid_foreign_key(database_path):
    with pytest.raises(sqlite3.IntegrityError):
        with get_connection(database_path) as connection:
            insert_transaction(
                connection,
                recurring_transaction_id=999,
                occurrence_month="2027-01-01",
            )


def test_duplicate_recurring_occurrence(database_path):
    with get_connection(database_path) as connection:
        recurring_id = insert_recurring_transaction(connection)

        insert_transaction(
            connection,
            recurring_transaction_id=recurring_id,
            occurrence_month="2027-01-01",
        )

    with pytest.raises(sqlite3.IntegrityError):
        with get_connection(database_path) as connection:
            insert_transaction(
                connection,
                recurring_transaction_id=recurring_id,
                occurrence_month="2027-01-01",
                due_date="2027-01-25",
            )


def test_different_recurring_months(database_path):
    with get_connection(database_path) as connection:
        recurring_id = insert_recurring_transaction(connection)

        insert_transaction(
            connection,
            recurring_transaction_id=recurring_id,
            occurrence_month="2027-01-01",
        )

        insert_transaction(
            connection,
            recurring_transaction_id=recurring_id,
            occurrence_month="2027-02-01",
            due_date="2027-02-28",
        )

        result = connection.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()

        assert result[0] == 2


def test_identical_manual_transactions_are_allowed(database_path):
    with get_connection(database_path) as connection:
        insert_transaction(connection)
        insert_transaction(connection)

        result = connection.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()

        assert result[0] == 2


def test_database_initialization_preserves_data(database_path):
    with get_connection(database_path) as connection:
        insert_transaction(connection)

    initialize_database(database_path)

    with get_connection(database_path) as connection:
        result = connection.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()

        assert result[0] == 1
