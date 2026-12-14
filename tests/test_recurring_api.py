
import sqlite3

from contextlib import closing

import pytest


@pytest.fixture
def client(api_client, temp_database):
    """Return the shared API client and its temporary database."""

    return api_client, temp_database


@pytest.fixture
def recurring_data():
    """Return a valid monthly recurring transaction."""

    return {
        "description": "Mensalidade",
        "category": "Estudo",
        "type": "expense",
        "amount_cents": 1990,
        "due_day": 31,
        "start_date": "2028-01-01",
        "end_date": "2028-03-31",
    }


def test_list_empty_recurring(client):
    api, _ = client

    response = api.get("/recurring")

    assert response.status_code == 200
    assert response.json() == []


def test_create_and_retrieve_recurring(
    client,
    recurring_data,
):
    api, database_path = client

    response = api.post(
        "/recurring",
        json=recurring_data,
    )

    assert response.status_code == 201

    created = response.json()

    assert created["id"] > 0
    assert created["active"] is True

    for field, value in recurring_data.items():
        assert created[field] == value

    recurring_id = created["id"]

    response = api.get(
        f"/recurring/{recurring_id}"
    )

    assert response.status_code == 200
    assert response.json() == created

    response = api.get("/recurring")

    assert response.status_code == 200
    assert response.json() == [created]

    with closing(
        sqlite3.connect(database_path)
    ) as connection:

        count = connection.execute("""
            SELECT COUNT(*)
            FROM transactions
        """).fetchone()[0]

    assert count == 0


def test_recurring_not_found(client):
    api, _ = client

    response = api.get("/recurring/1")

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Recurring transaction 1 not found."
    }


@pytest.mark.parametrize(
    "recurring_id",
    [
        "0",
        "-1",
        "abc",
        "9223372036854775808",
    ],
)
def test_invalid_recurring_id(
    client,
    recurring_id,
):
    api, _ = client

    response = api.get(
        f"/recurring/{recurring_id}"
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "invalid_fields",
    [
        {"due_day": 32},
        {"amount_cents": 19.90},
        {"end_date": "2027-12-31"},
    ],
)
def test_invalid_recurring_data(
    client,
    recurring_data,
    invalid_fields,
):
    api, _ = client

    data = {
        **recurring_data,
        **invalid_fields,
    }

    response = api.post(
        "/recurring",
        json=data,
    )

    assert response.status_code == 422

    response = api.get("/recurring")

    assert response.status_code == 200
    assert response.json() == []


# Update and deactivation (criteria A1-A7, docs/ORIENTACAO_RECORRENCIAS.md)

NOT_FOUND = {"detail": "Recurring transaction 999 not found."}

MISSING = object()


def create_recurring(api, data):
    response = api.post("/recurring", json=data)

    assert response.status_code == 201

    return response.json()


def read_transaction(database_path, transaction_id):
    with closing(sqlite3.connect(database_path)) as connection:
        connection.row_factory = sqlite3.Row

        row = connection.execute(
            "SELECT * FROM transactions WHERE id = ?",
            (transaction_id,),
        ).fetchone()

    return dict(row)


def test_update_recurring(client, recurring_data):
    """A1: PUT replaces every editable field."""

    api, _ = client
    created = create_recurring(api, recurring_data)

    update = {
        "description": "Mensalidade reajustada",
        "category": "Educação",
        "type": "expense",
        "amount_cents": 2490,
        "due_day": 15,
        "start_date": "2028-02-01",
        "end_date": None,
        "active": True,
    }

    response = api.put(f"/recurring/{created['id']}", json=update)

    assert response.status_code == 200

    updated = response.json()

    assert updated == {**update, "id": created["id"]}
    assert api.get(f"/recurring/{created['id']}").json() == updated
    assert api.get("/recurring").json() == [updated]


def test_update_and_deactivate_missing_recurring(client, recurring_data):
    """A2: unknown IDs return 404 and create nothing."""

    api, _ = client

    response = api.put(
        "/recurring/999",
        json={**recurring_data, "active": True},
    )

    assert response.status_code == 404
    assert response.json() == NOT_FOUND

    response = api.patch("/recurring/999/deactivate")

    assert response.status_code == 404
    assert response.json() == NOT_FOUND

    assert api.get("/recurring").json() == []


@pytest.mark.parametrize(
    "invalid_fields",
    [
        pytest.param({"active": MISSING}, id="active-missing"),
        pytest.param({"active": "true"}, id="active-string"),
        pytest.param({"active": 1}, id="active-integer"),
        pytest.param({"due_day": 0}, id="due-day-0"),
        pytest.param({"due_day": 32}, id="due-day-32"),
        pytest.param({"amount_cents": 0}, id="amount-zero"),
        pytest.param({"amount_cents": 19.90}, id="amount-fraction"),
        pytest.param({"description": "   "}, id="blank-description"),
        pytest.param({"type": "transfer"}, id="unknown-type"),
        pytest.param({"end_date": "2027-12-31"}, id="inverted-dates"),
        pytest.param({"id": 5}, id="extra-field"),
    ],
)
def test_invalid_recurring_update(
    client,
    recurring_data,
    invalid_fields,
):
    """A3: invalid bodies return 422 and leave the rule unchanged."""

    api, _ = client
    created = create_recurring(api, recurring_data)

    data = {**recurring_data, "active": False, **invalid_fields}
    data = {
        field: value
        for field, value in data.items()
        if value is not MISSING
    }

    response = api.put(f"/recurring/{created['id']}", json=data)

    assert response.status_code == 422
    assert api.get(f"/recurring/{created['id']}").json() == created


@pytest.mark.parametrize("method", ["put", "patch"])
@pytest.mark.parametrize(
    "recurring_id",
    ["0", "-1", "abc", "9223372036854775808"],
)
def test_update_and_deactivate_invalid_id(
    client,
    recurring_data,
    method,
    recurring_id,
):
    """A3: invalid path IDs return 422."""

    api, _ = client

    if method == "put":
        response = api.put(
            f"/recurring/{recurring_id}",
            json={**recurring_data, "active": True},
        )
    else:
        response = api.patch(f"/recurring/{recurring_id}/deactivate")

    assert response.status_code == 422


def test_deactivate_is_idempotent(client, recurring_data):
    """A4: repeated deactivation keeps returning the inactive rule."""

    api, _ = client
    created = create_recurring(api, recurring_data)
    expected = {**created, "active": False}

    first = api.patch(f"/recurring/{created['id']}/deactivate")
    second = api.patch(f"/recurring/{created['id']}/deactivate")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == expected
    assert second.json() == expected
    assert api.get(f"/recurring/{created['id']}").json() == expected


def test_reactivate_with_put(client, recurring_data):
    """A5: PUT with active=true reactivates a deactivated rule."""

    api, _ = client
    created = create_recurring(api, recurring_data)

    response = api.patch(f"/recurring/{created['id']}/deactivate")

    assert response.json()["active"] is False

    response = api.put(
        f"/recurring/{created['id']}",
        json={**recurring_data, "active": True},
    )

    assert response.status_code == 200
    assert response.json() == created
    assert api.get(f"/recurring/{created['id']}").json() == created


def test_list_includes_deactivated_rules(client, recurring_data):
    """A6: GET /recurring lists active and inactive rules."""

    api, _ = client
    first = create_recurring(api, recurring_data)
    second = create_recurring(
        api,
        {**recurring_data, "description": "Aluguel", "due_day": 5},
    )

    api.patch(f"/recurring/{first['id']}/deactivate")

    response = api.get("/recurring")

    assert response.status_code == 200
    assert response.json() == [{**first, "active": False}, second]


def test_rule_changes_preserve_existing_parcels(client, recurring_data):
    """A7: updating or deactivating a rule never touches its parcels."""

    api, database_path = client
    created = create_recurring(api, recurring_data)

    # Monthly generation is not available yet: insert the parcel directly.
    with closing(sqlite3.connect(database_path)) as connection:
        with connection:
            parcel_id = connection.execute("""
                INSERT INTO transactions (
                    description, category, type, amount_cents, due_date,
                    recurring_transaction_id, occurrence_month
                )
                VALUES ('Mensalidade', 'Estudo', 'expense', 1990,
                        '2028-01-31', ?, '2028-01-01')
                RETURNING id
            """, (created["id"],)).fetchone()[0]

    before = read_transaction(database_path, parcel_id)

    response = api.put(
        f"/recurring/{created['id']}",
        json={
            **recurring_data,
            "description": "Mensalidade reajustada",
            "amount_cents": 2490,
            "due_day": 10,
            "start_date": "2028-02-01",
            "end_date": None,
            "active": True,
        },
    )

    assert response.status_code == 200

    response = api.patch(f"/recurring/{created['id']}/deactivate")

    assert response.status_code == 200
    assert read_transaction(database_path, parcel_id) == before

    response = api.get(f"/transactions/{parcel_id}")

    assert response.status_code == 200

    parcel = response.json()

    assert parcel["amount_cents"] == 1990
    assert parcel["due_date"] == "2028-01-31"
    assert parcel["status"] == "pending"
    assert parcel["recurring_transaction_id"] == created["id"]
    assert parcel["occurrence_month"] == "2028-01-01"
