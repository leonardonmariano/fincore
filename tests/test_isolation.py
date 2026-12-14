"""Guarantees provided by the shared test infrastructure (conftest.py)."""

import sqlite3

from pathlib import Path

import pytest

from app.database.connection import DATABASE_PATH, get_connection


@pytest.mark.parametrize(
    "open_database",
    [
        lambda: get_connection(),
        lambda: sqlite3.connect(DATABASE_PATH),
        lambda: sqlite3.connect(str(DATABASE_PATH)),
        lambda: sqlite3.connect(DATABASE_PATH.as_uri(), uri=True),
    ],
    ids=["get_connection", "path", "str", "uri"],
)
def test_main_database_cannot_be_opened(open_database):
    with pytest.raises(RuntimeError, match="main database"):
        with open_database():
            pass


def test_all_routers_share_the_temporary_database(
    api_client,
    temp_database,
    connection_modules,
):
    modules = connection_modules

    assert {module.__name__ for module in modules} >= {
        "app.routes.account",
        "app.routes.recurring",
        "app.routes.transaction",
    }

    for module in modules:
        with module.get_connection() as connection:
            database_file = connection.execute(
                "PRAGMA database_list"
            ).fetchone()["file"]

        assert Path(database_file).resolve() == temp_database.resolve(), (
            module.__name__
        )
