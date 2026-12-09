
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[2]
DATABASE_PATH = BASE_DIR / "fincore.db"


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
