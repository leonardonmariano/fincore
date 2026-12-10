
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app import main
from app.database.connection import get_connection
from app.database.schema import initialize_database
from app.routes import account as account_routes
from app.routes import transaction as transaction_routes


@pytest.fixture
def client(tmp_path, monkeypatch):
    database_path = tmp_path / "test_accounts.db"

    monkeypatch.setattr(
        main,
        "initialize_database",
        lambda: initialize_database(database_path),
    )

    monkeypatch.setattr(
        account_routes,
        "get_connection",
        lambda: get_connection(database_path),
    )

    monkeypatch.setattr(
        transaction_routes,
        "get_connection",
        lambda: get_connection(database_path),
    )

    with TestClient(main.app) as test_client:
        yield test_client


def create_transaction(
    client,
    transaction_type="expense",
    due_date="2027-01-15",
    amount_cents=150000,
):
    response = client.post(
        "/transactions",
        json={
            "description": "Test transaction",
            "category": "Operations",
            "type": transaction_type,
            "amount_cents": amount_cents,
            "due_date": due_date,
        },
    )

    assert response.status_code == 201

    return response.json()


@pytest.mark.parametrize(
    "endpoint",
    [
        "/accounts/payable",
        "/accounts/receivable",
        "/accounts/overdue",
        "/accounts/settled",
    ],
)
def test_empty_accounts(client, endpoint):
    response = client.get(endpoint)

    assert response.status_code == 200
    assert response.json() == []


def test_list_payable_accounts(client):
    expense = create_transaction(client, "expense")
    create_transaction(client, "income")

    response = client.get("/accounts/payable")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == expense["id"]
    assert response.json()[0]["type"] == "expense"


def test_list_receivable_accounts(client):
    create_transaction(client, "expense")
    income = create_transaction(client, "income")

    response = client.get("/accounts/receivable")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == income["id"]
    assert response.json()[0]["type"] == "income"


def test_list_overdue_accounts(client):
    overdue = create_transaction(
        client,
        due_date="2027-01-10",
    )

    create_transaction(
        client,
        due_date="2027-01-20",
    )

    response = client.get(
        "/accounts/overdue",
        params={"reference_date": "2027-01-15"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == overdue["id"]
    assert response.json()[0]["is_overdue"] is True


def test_account_due_today_is_not_overdue(client):
    create_transaction(
        client,
        due_date="2027-01-15",
    )

    response = client.get(
        "/accounts/overdue",
        params={"reference_date": "2027-01-15"},
    )

    assert response.status_code == 200
    assert response.json() == []


def test_overdue_flag_in_payable_accounts(client):
    create_transaction(
        client,
        due_date="2027-01-10",
    )

    response = client.get(
        "/accounts/payable",
        params={"reference_date": "2027-01-15"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["is_overdue"] is True


def test_invalid_reference_date(client):
    response = client.get(
        "/accounts/overdue",
        params={"reference_date": "invalid-date"},
    )

    assert response.status_code == 422


def test_invalid_settlement_date(client):
    transaction = create_transaction(client)

    response = client.patch(
        f"/transactions/{transaction['id']}/settle",
        json={"settlement_date": "invalid-date"},
    )

    assert response.status_code == 422


@pytest.mark.parametrize("transaction_id", [0, -1, "abc"])
def test_invalid_settlement_id(client, transaction_id):
    response = client.patch(
        f"/transactions/{transaction_id}/settle",
        json={"settlement_date": "2027-01-15"},
    )

    assert response.status_code == 422


@pytest.mark.parametrize("transaction_id", [0, -1, "abc"])
def test_invalid_cancellation_id(client, transaction_id):
    response = client.patch(
        f"/transactions/{transaction_id}/cancel",
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "transaction_type, endpoint",
    [
        ("expense", "/accounts/payable"),
        ("income", "/accounts/receivable"),
    ],
)
def test_settle_transaction(
    client,
    transaction_type,
    endpoint,
):
    transaction = create_transaction(
        client,
        transaction_type,
    )

    transaction_id = transaction["id"]

    response = client.patch(
        f"/transactions/{transaction_id}/settle",
        json={"settlement_date": "2027-01-12"},
    )

    assert response.status_code == 200

    account = response.json()

    assert account["id"] == transaction_id
    assert account["status"] == "settled"
    assert account["settlement_date"] == "2027-01-12"
    assert account["amount_cents"] == transaction["amount_cents"]
    assert account["is_overdue"] is False

    response = client.get(endpoint)

    assert response.status_code == 200
    assert response.json() == []

    response = client.get(
        f"/transactions/{transaction_id}"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "settled"


def test_duplicate_settlement_is_blocked(client):
    transaction = create_transaction(client)

    transaction_id = transaction["id"]

    first = client.patch(
        f"/transactions/{transaction_id}/settle",
        json={"settlement_date": "2027-01-12"},
    )

    second = client.patch(
        f"/transactions/{transaction_id}/settle",
        json={"settlement_date": "2027-01-20"},
    )

    assert first.status_code == 200
    assert second.status_code == 409

    response = client.get(
        f"/transactions/{transaction_id}"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "settled"
    assert response.json()["settlement_date"] == "2027-01-12"


def test_cancel_pending_transaction(client):
    transaction = create_transaction(client)

    transaction_id = transaction["id"]

    response = client.patch(
        f"/transactions/{transaction_id}/cancel"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert response.json()["settlement_date"] is None
    assert response.json()["is_overdue"] is False

    response = client.get("/accounts/payable")

    assert response.status_code == 200
    assert response.json() == []

    response = client.get(
        f"/transactions/{transaction_id}"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_cannot_cancel_settled_transaction(client):
    transaction = create_transaction(client)

    transaction_id = transaction["id"]

    settled = client.patch(
        f"/transactions/{transaction_id}/settle",
        json={"settlement_date": "2027-01-15"},
    )

    assert settled.status_code == 200

    response = client.patch(
        f"/transactions/{transaction_id}/cancel"
    )

    assert response.status_code == 409


def test_cannot_settle_cancelled_transaction(client):
    transaction = create_transaction(client)

    transaction_id = transaction["id"]

    cancelled = client.patch(
        f"/transactions/{transaction_id}/cancel"
    )

    assert cancelled.status_code == 200

    response = client.patch(
        f"/transactions/{transaction_id}/settle",
        json={"settlement_date": "2027-01-15"},
    )

    assert response.status_code == 409


def test_settle_nonexistent_transaction(client):
    response = client.patch(
        "/transactions/999999/settle",
        json={"settlement_date": "2027-01-15"},
    )

    assert response.status_code == 404


def test_cancel_nonexistent_transaction(client):
    response = client.patch(
        "/transactions/999999/cancel"
    )

    assert response.status_code == 404


def test_list_settled_accounts(client):
    income = create_transaction(client, "income")
    expense = create_transaction(client, "expense")

    create_transaction(client, "expense")

    for transaction in (income, expense):
        response = client.patch(
            f"/transactions/{transaction['id']}/settle",
            json={"settlement_date": "2027-01-15"},
        )

        assert response.status_code == 200

    response = client.get("/accounts/settled")

    assert response.status_code == 200

    accounts = response.json()

    assert len(accounts) == 2

    assert {account["id"] for account in accounts} == {
        income["id"],
        expense["id"],
    }

    assert all(
        account["status"] == "settled"
        for account in accounts
    )

    assert all(
        account["is_overdue"] is False
        for account in accounts
    )


def test_concurrent_settlement(client):
    transaction = create_transaction(client)

    transaction_id = transaction["id"]

    barrier = Barrier(2, timeout=10)

    def settle(settlement_date):
        barrier.wait()

        return client.patch(
            f"/transactions/{transaction_id}/settle",
            json={
                "settlement_date": settlement_date,
            },
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(
            executor.map(
                settle,
                [
                    "2027-01-15",
                    "2027-01-16",
                ],
            )
        )

    status_codes = sorted(
        response.status_code
        for response in responses
    )

    assert status_codes == [200, 409]

    successful_response = next(
        response
        for response in responses
        if response.status_code == 200
    )

    response = client.get(
        f"/transactions/{transaction_id}"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "settled"

    assert (
        response.json()["settlement_date"]
        == successful_response.json()["settlement_date"]
    )
