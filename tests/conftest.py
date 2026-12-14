"""Shared fixtures for the official FinCore test suite.

Every API integration scenario runs against a single temporary SQLite
database shared by all routers. Any attempt to open the main database
while the tests run fails immediately.
"""

import importlib
import os
import pkgutil
import sqlite3

from collections.abc import Iterator
from functools import partial
from pathlib import Path
from types import ModuleType
from urllib.parse import urlsplit
from urllib.request import url2pathname

import pytest

from fastapi.testclient import TestClient

import app
import app.main as main

from app.database import connection as connection_module
from app.database.schema import initialize_database


# The default file and, when FINCORE_DATABASE_PATH is set, the
# configured one: tests must never open either.
MAIN_DATABASES = {
    connection_module.DEFAULT_DATABASE_PATH.resolve(),
    connection_module.DATABASE_PATH.resolve(),
}


class MainDatabaseAccessError(RuntimeError):
    """Raised when a test tries to open the main database."""


def _normalize(path: Path) -> str:
    return os.path.normcase(str(path.resolve()))


def _opens_main_database(database: object, uri: bool) -> bool:
    """Tell whether a sqlite3.connect() target is the main database."""

    name = os.fsdecode(database)

    if uri and name.startswith("file:"):
        name = url2pathname(urlsplit(name).path)

    if name in ("", ":memory:"):
        return False

    return _normalize(Path(name)) in {
        _normalize(path) for path in MAIN_DATABASES
    }


@pytest.fixture(autouse=True)
def block_main_database(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any test that tries to open the main database."""

    original_connect = sqlite3.connect

    def guarded_connect(database, *args, **kwargs):
        if _opens_main_database(database, kwargs.get("uri", False)):
            raise MainDatabaseAccessError(
                "Tests must not open the main database: "
                f"{os.fsdecode(database)}"
            )

        return original_connect(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", guarded_connect)


def modules_using_get_connection() -> list[ModuleType]:
    """Return application modules that open connections themselves.

    The database package is excluded: it defines get_connection and
    always receives an explicit path from its callers.
    """

    modules = []

    for module_info in pkgutil.walk_packages(app.__path__, prefix="app."):
        if module_info.name.startswith("app.database"):
            continue

        module = importlib.import_module(module_info.name)

        if getattr(module, "get_connection", None) is (
            connection_module.get_connection
        ):
            modules.append(module)

    return modules


# Discovered once, before any test replaces get_connection.
CONNECTION_MODULES = modules_using_get_connection()


@pytest.fixture
def connection_modules() -> list[ModuleType]:
    """Application modules whose connections the API client redirects."""

    return list(CONNECTION_MODULES)


@pytest.fixture
def temp_database(tmp_path: Path) -> Path:
    """Path of the temporary database used by one test scenario."""

    return tmp_path / "fincore_test.db"


@pytest.fixture
def api_client(
    temp_database: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    """API client whose routers all share one temporary database."""

    monkeypatch.setattr(
        main,
        "initialize_database",
        partial(initialize_database, temp_database),
    )

    for module in CONNECTION_MODULES:
        monkeypatch.setattr(
            module,
            "get_connection",
            partial(connection_module.get_connection, temp_database),
        )

    with TestClient(main.app) as client:
        yield client
