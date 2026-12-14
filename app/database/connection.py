
import os
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import closing, contextmanager
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_PATH = BASE_DIR / "fincore.db"


def configured_database_path(
    environ: Mapping[str, str] = os.environ,
) -> Path:
    """Database file: FINCORE_DATABASE_PATH when set, else the default.

    Containers point the variable at a mounted volume, so the data
    outlives the container.
    """

    configured = environ.get("FINCORE_DATABASE_PATH", "").strip()

    return Path(configured) if configured else DEFAULT_DATABASE_PATH


DATABASE_PATH = configured_database_path()


@contextmanager
def get_connection(
    database_path: Path = DATABASE_PATH,
) -> Iterator[sqlite3.Connection]:
    """Manage a SQLite connection and its transaction lifecycle."""

    with closing(
        sqlite3.connect(
            database_path,
            timeout=5.0,
            autocommit=True,
        )
    ) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.autocommit = False

        with connection:
            yield connection
