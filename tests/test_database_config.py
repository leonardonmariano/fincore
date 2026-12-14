"""Database location: FINCORE_DATABASE_PATH points it at a volume."""

import os
import sqlite3
import subprocess
import sys

from pathlib import Path

import pytest

from app.database.connection import (
    DEFAULT_DATABASE_PATH,
    configured_database_path,
    get_connection,
)
from app.database.schema import initialize_database
from conftest import MAIN_DATABASES, MainDatabaseAccessError


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_default_database_is_fincore_db_at_project_root():
    assert DEFAULT_DATABASE_PATH == PROJECT_ROOT / "fincore.db"
    assert configured_database_path({}) == DEFAULT_DATABASE_PATH


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_variable_keeps_default(value):
    assert configured_database_path(
        {"FINCORE_DATABASE_PATH": value}
    ) == DEFAULT_DATABASE_PATH


def test_variable_selects_database_file(tmp_path):
    target = tmp_path / "volume" / "fincore.db"

    assert configured_database_path(
        {"FINCORE_DATABASE_PATH": f"  {target}  "}
    ) == target


def test_configured_database_is_created_with_schema(tmp_path):
    target = configured_database_path(
        {"FINCORE_DATABASE_PATH": str(tmp_path / "fincore.db")}
    )

    initialize_database(target)

    with get_connection(target) as connection:
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    assert {"transactions", "recurring_transactions"} <= tables


def test_application_reads_variable_at_startup(tmp_path):
    target = tmp_path / "data" / "fincore.db"
    environment = {**os.environ, "FINCORE_DATABASE_PATH": str(target)}

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.database.connection import DATABASE_PATH;"
            "print(DATABASE_PATH)",
        ],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == str(target)


def test_guard_always_protects_default_database():
    assert DEFAULT_DATABASE_PATH.resolve() in MAIN_DATABASES

    with pytest.raises(MainDatabaseAccessError):
        sqlite3.connect(DEFAULT_DATABASE_PATH)
