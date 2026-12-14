
import sqlite3

import pytest

from app.database.connection import get_connection


def test_database_connection(tmp_path):
    database_path = tmp_path / "test.db"

    with get_connection(database_path) as connection:
        result = connection.execute("SELECT 1").fetchone()

        assert result[0] == 1

        foreign_keys = connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()

        assert foreign_keys[0] == 1


def test_connection_commit(tmp_path):
    database_path = tmp_path / "test.db"

    with get_connection(database_path) as connection:
        connection.execute(
            "CREATE TABLE sample (id INTEGER PRIMARY KEY)"
        )
        connection.execute(
            "INSERT INTO sample (id) VALUES (?)", (1,)
        )

    with get_connection(database_path) as connection:
        result = connection.execute(
            "SELECT COUNT(*) FROM sample"
        ).fetchone()

        assert result[0] == 1


def test_connection_rollback(tmp_path):
    database_path = tmp_path / "test.db"

    with get_connection(database_path) as connection:
        connection.execute(
            "CREATE TABLE sample (id INTEGER PRIMARY KEY)"
        )

    with pytest.raises(RuntimeError):
        with get_connection(database_path) as connection:
            connection.execute(
                "INSERT INTO sample (id) VALUES (?)", (1,)
            )

            raise RuntimeError("Simulated failure")

    with get_connection(database_path) as connection:
        result = connection.execute(
            "SELECT COUNT(*) FROM sample"
        ).fetchone()

        assert result[0] == 0


def test_connection_is_closed(tmp_path):
    database_path = tmp_path / "test.db"

    with get_connection(database_path) as connection:
        connection.execute("SELECT 1")

    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")
