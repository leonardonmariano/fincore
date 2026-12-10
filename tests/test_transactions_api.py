
import pytest

from fastapi.testclient import TestClient

from app import main
from app.database.connection import get_connection
from app.database.schema import initialize_database
from app.routes import transaction as transaction_routes


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Create an isolated API test client."""

    database_path = tmp_path / "test_api.db"

    monkeypatch.setattr(
        main,
        "initialize_database",
        lambda: initialize_database(database_path),
    )

    monkeypatch.setattr(
        transaction_routes,
        "get_connection",
        lambda: get_connection(database_path),
    )

    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture
def transaction_data():
    """Provide a valid financial transaction."""

    return {
        "description": "Office rent",
        "category": "Infrastructure",
        "type": "expense",
        "amount_cents": 150000,
        "due_date": "2027-01-31",
    }


def test_health_check(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_empty_transaction_list(client):
    response = client.get("/transactions")

    assert response.status_code == 200
    assert response.json() == []


def test_create_transaction(client, transaction_data):
    response = client.post(
        "/transactions",
        json=transaction_data,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] > 0
    assert data["description"] == "Office rent"
    assert data["amount_cents"] == 150000
    assert data["status"] == "pending"
    assert data["settlement_date"] is None


def test_list_transactions(client, transaction_data):
    created = client.post(
        "/transactions",
        json=transaction_data,
    )

    assert created.status_code == 201

    response = client.get("/transactions")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == created.json()["id"]


def test_get_transaction(client, transaction_data):
    created = client.post(
        "/transactions",
        json=transaction_data,
    )

    assert created.status_code == 201

    transaction_id = created.json()["id"]

    response = client.get(
        f"/transactions/{transaction_id}"
    )

    assert response.status_code == 200
    assert response.json() == created.json()


def test_update_transaction(client, transaction_data):
    created = client.post(
        "/transactions",
        json=transaction_data,
    )

    assert created.status_code == 201

    transaction_id = created.json()["id"]

    updated_data = {
        **transaction_data,
        "description": "Updated rent",
        "amount_cents": 180000,
        "due_date": "2027-02-10",
    }

    response = client.put(
        f"/transactions/{transaction_id}",
        json=updated_data,
    )

    assert response.status_code == 200
    assert response.json()["amount_cents"] == 180000
    assert response.json()["description"] == "Updated rent"

    persisted = client.get(
        f"/transactions/{transaction_id}"
    )

    assert persisted.status_code == 200
    assert persisted.json()["amount_cents"] == 180000
    assert persisted.json()["due_date"] == "2027-02-10"


def test_delete_transaction(client, transaction_data):
    created = client.post(
        "/transactions",
        json=transaction_data,
    )

    assert created.status_code == 201

    transaction_id = created.json()["id"]

    response = client.delete(
        f"/transactions/{transaction_id}"
    )

    assert response.status_code == 204
    assert response.content == b""

    response = client.get(
        f"/transactions/{transaction_id}"
    )

    assert response.status_code == 404
    assert client.get("/transactions").json() == []


def test_transaction_not_found(client):
    response = client.get("/transactions/99999")

    assert response.status_code == 404
    assert "detail" in response.json()


def test_update_nonexistent_transaction(
    client,
    transaction_data,
):
    response = client.put(
        "/transactions/99999",
        json=transaction_data,
    )

    assert response.status_code == 404


def test_delete_nonexistent_transaction(client):
    response = client.delete("/transactions/99999")

    assert response.status_code == 404


@pytest.mark.parametrize(
    "overrides",
    [
        {"amount_cents": 0},
        {"amount_cents": -100},
        {"amount_cents": 10.5},
        {"amount_cents": "1500"},
        {"amount_cents": True},
        {"description": ""},
        {"description": "   "},
        {"category": ""},
        {"type": "invalid"},
        {"due_date": "2027-02-30"},
        {"status": "settled"},
    ],
)
def test_invalid_transaction(
    client,
    transaction_data,
    overrides,
):
    response = client.post(
        "/transactions",
        json={**transaction_data, **overrides},
    )

    assert response.status_code == 422

    assert client.get("/transactions").json() == []


@pytest.mark.parametrize("transaction_id", [0, -1, "abc"])
def test_invalid_transaction_id(client, transaction_id):
    response = client.get(
        f"/transactions/{transaction_id}"
    )

    assert response.status_code == 422


def test_create_income(client, transaction_data):
    data = {
        **transaction_data,
        "description": "Consulting revenue",
        "category": "Services",
        "type": "income",
        "amount_cents": 500000,
    }

    response = client.post(
        "/transactions",
        json=data,
    )

    assert response.status_code == 201
    assert response.json()["type"] == "income"
    assert response.json()["amount_cents"] == 500000
