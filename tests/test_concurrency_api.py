"""Regression tests for concurrent writes and SQLite failures.

Races are reproduced deterministically: a competing request is sent
through the API, and committed, exactly before the repository write of
the request under test. Thread tests then check the same invariants
under real concurrency.

SQLite locks are real (a second connection holds them); only the codes
that cannot be produced through the API (LOCKED and the extended BUSY
variants) are raised directly by a repository.
"""

import sqlite3

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.database.connection import get_connection
from app.repositories.account import AccountRepository
from app.repositories.recurring import RecurringRepository
from app.repositories.report import ReportRepository
from app.repositories.transaction import TransactionRepository


BUSY = {
    "detail": "Database temporarily unavailable. Please try again shortly."
}
DATABASE_ERROR = {"detail": "An unexpected database error occurred."}

ORIGINAL = {
    "description": "Internet",
    "category": "Serviços",
    "type": "expense",
    "amount_cents": 12000,
    "due_date": "2027-01-20",
}
EDIT_A = {
    "description": "Internet fibra",
    "category": "Serviços",
    "type": "expense",
    "amount_cents": 15000,
    "due_date": "2027-01-22",
}
EDIT_B = {
    "description": "Internet rádio",
    "category": "Telecom",
    "type": "income",
    "amount_cents": 9900,
    "due_date": "2027-01-25",
}
SETTLEMENT = {"settlement_date": "2027-01-18"}
RULE = {
    "description": "Academia",
    "category": "Saúde",
    "type": "expense",
    "amount_cents": 9900,
    "due_day": 7,
    "start_date": "2027-01-01",
    "end_date": None,
}

EDITABLE_FIELDS = tuple(ORIGINAL)
REPETITIONS = 10


@pytest.fixture
def client(api_client):
    return api_client


def create_transaction(client, data=ORIGINAL) -> int:
    response = client.post("/transactions", json=data)

    assert response.status_code == 201

    return response.json()["id"]


def stored_transaction(database, transaction_id) -> dict | None:
    with get_connection(database) as connection:
        row = connection.execute(
            "SELECT * FROM transactions WHERE id = ?",
            (transaction_id,),
        ).fetchone()

    return None if row is None else dict(row)


def snapshot(database) -> dict[str, list[tuple]]:
    """Every row of the financial tables, in a stable order."""

    with get_connection(database) as connection:
        return {
            table: [
                tuple(row)
                for row in connection.execute(
                    f"SELECT * FROM {table} ORDER BY id"
                )
            ]
            for table in ("transactions", "recurring_transactions")
        }


def editable(row: dict) -> dict:
    return {field: row[field] for field in EDITABLE_FIELDS}


def run_competitor_before(monkeypatch, cls, method, competitor):
    """Run `competitor` once, right before the first `cls.method` call.

    The competitor is a complete API request: it commits on its own
    connection before the request under test writes anything.
    """

    original = getattr(cls, method)
    state = {"done": False}
    results = []

    def wrapper(self, *args, **kwargs):
        if not state["done"]:
            state["done"] = True
            results.append(competitor())

        return original(self, *args, **kwargs)

    monkeypatch.setattr(cls, method, wrapper)

    return results


def short_busy_timeout(monkeypatch):
    """Make every new connection give up on a lock after 50 ms."""

    connect = sqlite3.connect

    def quick_connect(*args, **kwargs):
        kwargs["timeout"] = 0.05
        return connect(*args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", quick_connect)


def database_error(message, code):
    error = sqlite3.OperationalError(message)

    if code is not None:
        error.sqlite_errorcode = code

    return error


# --------------------------------------------------------------------------
# Deterministic races
# --------------------------------------------------------------------------


def test_edit_loses_to_settlement_committed_first(
    client, temp_database, monkeypatch
):
    transaction_id = create_transaction(client)
    competitor = run_competitor_before(
        monkeypatch,
        TransactionRepository,
        "update",
        lambda: client.patch(
            f"/transactions/{transaction_id}/settle", json=SETTLEMENT
        ),
    )

    response = client.put(f"/transactions/{transaction_id}", json=EDIT_A)

    assert competitor[0].status_code == 200
    assert response.status_code == 409
    assert response.json() == {
        "detail": "Only pending transactions can be updated."
    }

    row = stored_transaction(temp_database, transaction_id)

    assert row["status"] == "settled"
    assert row["settlement_date"] == SETTLEMENT["settlement_date"]
    assert editable(row) == ORIGINAL


def test_settlement_after_committed_edit_keeps_the_edit(
    client, temp_database, monkeypatch
):
    transaction_id = create_transaction(client)
    competitor = run_competitor_before(
        monkeypatch,
        AccountRepository,
        "settle",
        lambda: client.put(f"/transactions/{transaction_id}", json=EDIT_A),
    )

    response = client.patch(
        f"/transactions/{transaction_id}/settle", json=SETTLEMENT
    )

    assert competitor[0].status_code == 200
    assert response.status_code == 200
    assert editable(response.json()) == EDIT_A

    row = stored_transaction(temp_database, transaction_id)

    assert row["status"] == "settled"
    assert editable(row) == EDIT_A


def test_delete_loses_to_settlement_committed_first(
    client, temp_database, monkeypatch
):
    transaction_id = create_transaction(client)
    competitor = run_competitor_before(
        monkeypatch,
        TransactionRepository,
        "delete",
        lambda: client.patch(
            f"/transactions/{transaction_id}/settle", json=SETTLEMENT
        ),
    )

    response = client.delete(f"/transactions/{transaction_id}")

    assert competitor[0].status_code == 200
    assert response.status_code == 409
    assert response.json() == {
        "detail": "Only pending transactions can be deleted."
    }
    assert stored_transaction(temp_database, transaction_id)["status"] == (
        "settled"
    )


def test_settlement_after_committed_delete_is_not_found(
    client, temp_database, monkeypatch
):
    transaction_id = create_transaction(client)
    competitor = run_competitor_before(
        monkeypatch,
        AccountRepository,
        "settle",
        lambda: client.delete(f"/transactions/{transaction_id}"),
    )

    response = client.patch(
        f"/transactions/{transaction_id}/settle", json=SETTLEMENT
    )

    assert competitor[0].status_code == 204
    assert response.status_code == 404
    assert stored_transaction(temp_database, transaction_id) is None


def test_competing_edits_keep_one_whole_version(
    client, temp_database, monkeypatch
):
    transaction_id = create_transaction(client)
    competitor = run_competitor_before(
        monkeypatch,
        TransactionRepository,
        "update",
        lambda: client.put(f"/transactions/{transaction_id}", json=EDIT_B),
    )

    response = client.put(f"/transactions/{transaction_id}", json=EDIT_A)

    assert competitor[0].status_code == 200
    assert response.status_code == 200

    row = stored_transaction(temp_database, transaction_id)

    # The last commit wins with all of its fields: no mix of versions.
    assert editable(row) == EDIT_A
    assert row["status"] == "pending"


def test_second_delete_is_not_found(client, temp_database, monkeypatch):
    transaction_id = create_transaction(client)
    competitor = run_competitor_before(
        monkeypatch,
        TransactionRepository,
        "delete",
        lambda: client.delete(f"/transactions/{transaction_id}"),
    )

    response = client.delete(f"/transactions/{transaction_id}")

    assert competitor[0].status_code == 204
    assert response.status_code == 404
    assert stored_transaction(temp_database, transaction_id) is None


# --------------------------------------------------------------------------
# Real concurrency
# --------------------------------------------------------------------------


def run_together(*requests):
    """Start the requests at the same time and return their responses."""

    barrier = Barrier(len(requests), timeout=10)

    def run(request):
        barrier.wait()
        return request()

    with ThreadPoolExecutor(max_workers=len(requests)) as executor:
        return list(executor.map(run, requests))


@pytest.mark.parametrize("attempt", range(REPETITIONS))
def test_simultaneous_edits_keep_one_whole_version(
    client, temp_database, attempt
):
    transaction_id = create_transaction(client)
    path = f"/transactions/{transaction_id}"

    responses = run_together(
        lambda: client.put(path, json=EDIT_A),
        lambda: client.put(path, json=EDIT_B),
    )

    assert [r.status_code for r in responses] == [200, 200]
    assert editable(stored_transaction(temp_database, transaction_id)) in (
        EDIT_A,
        EDIT_B,
    )


@pytest.mark.parametrize("attempt", range(REPETITIONS))
def test_simultaneous_deletes_remove_once(client, temp_database, attempt):
    transaction_id = create_transaction(client)
    path = f"/transactions/{transaction_id}"

    responses = run_together(
        lambda: client.delete(path),
        lambda: client.delete(path),
    )

    assert sorted(r.status_code for r in responses) == [204, 404]
    assert stored_transaction(temp_database, transaction_id) is None


@pytest.mark.parametrize("attempt", range(REPETITIONS))
def test_simultaneous_edit_and_settlement(client, temp_database, attempt):
    transaction_id = create_transaction(client)

    edit, settle = run_together(
        lambda: client.put(f"/transactions/{transaction_id}", json=EDIT_A),
        lambda: client.patch(
            f"/transactions/{transaction_id}/settle", json=SETTLEMENT
        ),
    )
    row = stored_transaction(temp_database, transaction_id)

    assert settle.status_code == 200
    assert row["status"] == "settled"
    assert row["settlement_date"] == SETTLEMENT["settlement_date"]

    if edit.status_code == 200:
        # The edit committed first and the settlement kept it.
        assert editable(row) == EDIT_A
        assert editable(settle.json()) == EDIT_A
    else:
        assert edit.status_code == 409
        assert editable(row) == ORIGINAL


@pytest.mark.parametrize("attempt", range(REPETITIONS))
def test_simultaneous_delete_and_settlement(client, temp_database, attempt):
    transaction_id = create_transaction(client)

    delete, settle = run_together(
        lambda: client.delete(f"/transactions/{transaction_id}"),
        lambda: client.patch(
            f"/transactions/{transaction_id}/settle", json=SETTLEMENT
        ),
    )
    row = stored_transaction(temp_database, transaction_id)

    if delete.status_code == 204:
        assert settle.status_code == 404
        assert row is None
    else:
        assert (delete.status_code, settle.status_code) == (409, 200)
        assert row["status"] == "settled"


# --------------------------------------------------------------------------
# SQLite BUSY and LOCKED: 503 with Retry-After
# --------------------------------------------------------------------------


WRITE_REQUESTS = {
    "create": lambda c, t, r: c.post("/transactions", json=EDIT_A),
    "update": lambda c, t, r: c.put(f"/transactions/{t}", json=EDIT_A),
    "delete": lambda c, t, r: c.delete(f"/transactions/{t}"),
    "settle": lambda c, t, r: c.patch(
        f"/transactions/{t}/settle", json=SETTLEMENT
    ),
    "cancel": lambda c, t, r: c.patch(f"/transactions/{t}/cancel"),
    "create-rule": lambda c, t, r: c.post("/recurring", json=RULE),
    "update-rule": lambda c, t, r: c.put(
        f"/recurring/{r}", json={**RULE, "amount_cents": 1, "active": True}
    ),
    "deactivate-rule": lambda c, t, r: c.patch(f"/recurring/{r}/deactivate"),
    "generate": lambda c, t, r: c.post(
        "/recurring/generate",
        json={"start_date": "2027-01-01", "end_date": "2027-03-31"},
    ),
}

SUCCESS_STATUS = {
    "create": 201,
    "update": 200,
    "delete": 204,
    "settle": 200,
    "cancel": 200,
    "create-rule": 201,
    "update-rule": 200,
    "deactivate-rule": 200,
    "generate": 200,
}

READ_REQUESTS = [
    "/transactions",
    "/recurring",
    "/accounts/payable",
    "/accounts/overdue?reference_date=2027-02-01",
    "/cash-flow?start_date=2027-01-01&end_date=2027-01-31",
    "/reports?start_date=2027-01-01&end_date=2027-01-31",
]


@pytest.fixture
def records(client):
    """One pending transaction and one active rule: (ids)."""

    transaction_id = create_transaction(client)
    response = client.post("/recurring", json=RULE)

    assert response.status_code == 201

    return transaction_id, response.json()["id"]


@pytest.mark.parametrize("operation", WRITE_REQUESTS)
def test_write_blocked_by_real_lock_returns_503_and_changes_nothing(
    client, temp_database, monkeypatch, records, operation
):
    transaction_id, rule_id = records
    request = WRITE_REQUESTS[operation]
    before = snapshot(temp_database)
    short_busy_timeout(monkeypatch)

    blocker = sqlite3.connect(temp_database, autocommit=True)

    try:
        blocker.execute("BEGIN IMMEDIATE")
        response = request(client, transaction_id, rule_id)
    finally:
        blocker.execute("ROLLBACK")
        blocker.close()

    assert response.status_code == 503
    assert response.headers["retry-after"] == "1"
    assert response.json() == BUSY
    assert snapshot(temp_database) == before

    # The lock is gone: the same request now succeeds.
    retried = request(client, transaction_id, rule_id)

    assert retried.status_code == SUCCESS_STATUS[operation]


@pytest.mark.parametrize("path", READ_REQUESTS)
def test_read_blocked_by_exclusive_lock_returns_503(
    client, temp_database, monkeypatch, records, path
):
    short_busy_timeout(monkeypatch)
    blocker = sqlite3.connect(temp_database, autocommit=True)

    try:
        blocker.execute("BEGIN EXCLUSIVE")
        response = client.get(path)
    finally:
        blocker.execute("ROLLBACK")
        blocker.close()

    assert response.status_code == 503
    assert response.headers["retry-after"] == "1"
    assert response.json() == BUSY
    assert client.get(path).status_code == 200


@pytest.mark.parametrize(
    "code",
    [
        sqlite3.SQLITE_BUSY,
        sqlite3.SQLITE_BUSY_SNAPSHOT,
        sqlite3.SQLITE_BUSY_TIMEOUT,
        sqlite3.SQLITE_LOCKED,
        sqlite3.SQLITE_LOCKED_SHAREDCACHE,
        sqlite3.SQLITE_LOCKED_VTAB,
    ],
)
def test_busy_and_locked_codes_return_503(client, monkeypatch, code):
    def fail(self, *args, **kwargs):
        raise database_error("database table is locked", code)

    monkeypatch.setattr(ReportRepository, "find_movements", fail)

    response = client.get(
        "/reports?start_date=2027-01-01&end_date=2027-01-31"
    )

    assert response.status_code == 503
    assert response.headers["retry-after"] == "1"
    assert response.json() == BUSY


@pytest.mark.parametrize(
    "code",
    [
        None,
        sqlite3.SQLITE_ERROR,
        sqlite3.SQLITE_READONLY,
        sqlite3.SQLITE_IOERR,
        sqlite3.SQLITE_CORRUPT,
        sqlite3.SQLITE_FULL,
    ],
)
def test_other_database_errors_return_500_without_details(
    client, monkeypatch, code
):
    secret = "C:/servidor/interno/fincore.db"

    def fail(self, *args, **kwargs):
        raise database_error(f"disk failure at {secret}", code)

    monkeypatch.setattr(TransactionRepository, "find_all", fail)

    response = client.get("/transactions")

    assert response.status_code == 500
    assert "retry-after" not in response.headers
    assert response.json() == DATABASE_ERROR
    assert secret not in response.text


# --------------------------------------------------------------------------
# Rollback after failures
# --------------------------------------------------------------------------


FAILING_WRITES = {
    "create": (TransactionRepository, "create"),
    "update": (TransactionRepository, "update"),
    "delete": (TransactionRepository, "delete"),
    "settle": (AccountRepository, "settle"),
    "cancel": (AccountRepository, "cancel"),
    "create-rule": (RecurringRepository, "create"),
    "update-rule": (RecurringRepository, "update"),
    "deactivate-rule": (RecurringRepository, "deactivate"),
    "generate": (RecurringRepository, "create_occurrence"),
}


@pytest.mark.parametrize(
    ("code", "status", "body"),
    [
        pytest.param(sqlite3.SQLITE_BUSY, 503, BUSY, id="busy"),
        pytest.param(sqlite3.SQLITE_FULL, 500, DATABASE_ERROR, id="full"),
    ],
)
@pytest.mark.parametrize("operation", FAILING_WRITES)
def test_failure_after_write_rolls_back_and_releases_lock(
    client, temp_database, monkeypatch, records, operation, code, status, body
):
    transaction_id, rule_id = records
    cls, method = FAILING_WRITES[operation]
    original = getattr(cls, method)
    calls = []

    def write_then_fail(self, *args, **kwargs):
        calls.append(original(self, *args, **kwargs))
        raise database_error("simulated failure after the write", code)

    before = snapshot(temp_database)
    monkeypatch.setattr(cls, method, write_then_fail)

    response = WRITE_REQUESTS[operation](client, transaction_id, rule_id)

    assert calls, "the write ran before the failure"
    assert response.status_code == status
    assert response.json() == body
    assert snapshot(temp_database) == before

    # Nothing stays locked: a new write succeeds at once.
    monkeypatch.setattr(cls, method, original)
    short_busy_timeout(monkeypatch)

    assert client.post("/transactions", json=EDIT_B).status_code == 201


def test_unexpected_error_after_write_rolls_back(
    client, temp_database, monkeypatch, records
):
    transaction_id, _ = records
    original = TransactionRepository.update

    def write_then_fail(self, *args, **kwargs):
        original(self, *args, **kwargs)
        raise RuntimeError("simulated failure")

    before = snapshot(temp_database)
    monkeypatch.setattr(TransactionRepository, "update", write_then_fail)

    with pytest.raises(RuntimeError, match="simulated failure"):
        client.put(f"/transactions/{transaction_id}", json=EDIT_A)

    assert snapshot(temp_database) == before
