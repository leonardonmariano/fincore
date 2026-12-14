"""Monthly generation of recurring transactions (criteria G1-G12).

Contracts and criteria: docs/ORIENTACAO_RECORRENCIAS.md, section 2.
"""

import sqlite3
import time

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

import pytest

from app.repositories.recurring import RecurringRepository


BASE_RULE = {
    "description": "Mensalidade",
    "category": "Estudo",
    "type": "expense",
    "amount_cents": 1990,
    "due_day": 31,
    "start_date": "2028-01-01",
    "end_date": "2028-03-31",
}

BASE_PERIOD = {
    "start_date": "2028-01-01",
    "end_date": "2028-03-31",
}

NOTHING_GENERATED = {
    "generated_count": 0,
    "skipped_count": 0,
    "transactions": [],
}


def create_rule(api, **overrides):
    response = api.post("/recurring", json={**BASE_RULE, **overrides})

    assert response.status_code == 201

    return response.json()


def generate(api, start_date="2028-01-01", end_date="2028-03-31"):
    response = api.post(
        "/recurring/generate",
        json={"start_date": start_date, "end_date": end_date},
    )

    assert response.status_code == 200, response.text

    return response.json()


def due_dates(result):
    return [
        transaction["due_date"]
        for transaction in result["transactions"]
    ]


def stored_parcels(database_path):
    with closing(sqlite3.connect(database_path)) as connection:
        connection.row_factory = sqlite3.Row

        rows = connection.execute("""
            SELECT *
            FROM transactions
            ORDER BY recurring_transaction_id, occurrence_month
        """).fetchall()

    return [dict(row) for row in rows]


# G1 - first generation

def test_first_generation(api_client, temp_database):
    rule = create_rule(api_client)

    result = generate(api_client)

    assert result["generated_count"] == 3
    assert result["skipped_count"] == 0

    assert [
        (transaction["due_date"], transaction["occurrence_month"])
        for transaction in result["transactions"]
    ] == [
        ("2028-01-31", "2028-01-01"),
        ("2028-02-29", "2028-02-01"),
        ("2028-03-31", "2028-03-01"),
    ]

    for transaction in result["transactions"]:
        assert transaction == {
            "id": transaction["id"],
            "description": "Mensalidade",
            "category": "Estudo",
            "type": "expense",
            "amount_cents": 1990,
            "due_date": transaction["due_date"],
            "status": "pending",
            "settlement_date": None,
            "recurring_transaction_id": rule["id"],
            "occurrence_month": transaction["occurrence_month"],
        }

        response = api_client.get(f"/transactions/{transaction['id']}")

        assert response.json() == transaction

    assert len(stored_parcels(temp_database)) == 3


# G2 - re-execution without duplicates; HTTP 200 when nothing is generated

def test_second_generation_skips_existing(api_client, temp_database):
    create_rule(api_client)
    generate(api_client)
    before = stored_parcels(temp_database)

    result = generate(api_client)

    assert result == {
        "generated_count": 0,
        "skipped_count": 3,
        "transactions": [],
    }
    assert stored_parcels(temp_database) == before


def test_generation_without_rules(api_client, temp_database):
    assert generate(api_client) == NOTHING_GENERATED
    assert stored_parcels(temp_database) == []


# G3 - short months, leap years, year boundary and date limits

def test_short_months_in_common_year(api_client):
    create_rule(
        api_client,
        start_date="2027-01-01",
        end_date="2027-12-31",
    )

    result = generate(api_client, "2027-01-01", "2027-12-31")

    assert due_dates(result) == [
        "2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30",
        "2027-05-31", "2027-06-30", "2027-07-31", "2027-08-31",
        "2027-09-30", "2027-10-31", "2027-11-30", "2027-12-31",
    ]


@pytest.mark.parametrize(
    ("due_day", "start_date", "end_date", "expected"),
    [
        pytest.param(31, "2028-02-01", "2028-02-29", "2028-02-29", id="leap-2028"),
        pytest.param(30, "2000-02-01", "2000-02-29", "2000-02-29", id="leap-2000"),
        pytest.param(29, "2100-02-01", "2100-02-28", "2100-02-28", id="common-2100"),
        pytest.param(29, "2027-02-01", "2027-02-28", "2027-02-28", id="common-2027"),
        pytest.param(31, "2028-04-01", "2028-04-30", "2028-04-30", id="april"),
    ],
)
def test_february_and_thirty_day_months(
    api_client,
    due_day,
    start_date,
    end_date,
    expected,
):
    create_rule(
        api_client,
        due_day=due_day,
        start_date=start_date,
        end_date=None,
    )

    result = generate(api_client, start_date, end_date)

    assert due_dates(result) == [expected]


def test_december_to_january(api_client):
    create_rule(api_client, start_date="2027-11-01", end_date=None)

    result = generate(api_client, "2027-12-01", "2028-02-29")

    assert [
        (transaction["due_date"], transaction["occurrence_month"])
        for transaction in result["transactions"]
    ] == [
        ("2027-12-31", "2027-12-01"),
        ("2028-01-31", "2028-01-01"),
        ("2028-02-29", "2028-02-01"),
    ]


def test_last_date_supported_by_python(api_client):
    create_rule(api_client, start_date="9999-11-01", end_date=None)

    result = generate(api_client, "9999-11-01", "9999-12-31")

    assert due_dates(result) == ["9999-11-30", "9999-12-31"]


# G4 - period wider than, or outside of, the rule validity

def test_period_wider_than_validity(api_client):
    create_rule(api_client)

    result = generate(api_client, "2027-11-01", "2028-06-30")

    assert due_dates(result) == ["2028-01-31", "2028-02-29", "2028-03-31"]


def test_period_outside_validity(api_client, temp_database):
    create_rule(api_client)

    assert generate(api_client, "2029-01-01", "2029-12-31") == NOTHING_GENERATED
    assert stored_parcels(temp_database) == []


# G5 - partial periods

def test_partial_then_full_period(api_client, temp_database):
    create_rule(api_client)

    first = generate(api_client, "2028-02-01", "2028-02-29")
    second = generate(api_client)

    assert (first["generated_count"], first["skipped_count"]) == (1, 0)
    assert due_dates(first) == ["2028-02-29"]

    assert (second["generated_count"], second["skipped_count"]) == (2, 1)
    assert due_dates(second) == ["2028-01-31", "2028-03-31"]

    assert len(stored_parcels(temp_database)) == 3


def test_due_date_must_fall_inside_requested_period(api_client):
    create_rule(api_client)

    assert generate(api_client, "2028-01-01", "2028-01-30") == NOTHING_GENERATED

    result = generate(api_client, "2028-01-31", "2028-01-31")

    assert due_dates(result) == ["2028-01-31"]


# G6 - only active rules generate; deactivation keeps generated parcels

def test_only_active_rules_generate(api_client):
    inactive = create_rule(api_client, description="Curso antigo")
    active = create_rule(api_client, description="Curso atual")

    api_client.patch(f"/recurring/{inactive['id']}/deactivate")

    result = generate(api_client)

    assert result["generated_count"] == 3
    assert {
        transaction["recurring_transaction_id"]
        for transaction in result["transactions"]
    } == {active["id"]}


def test_deactivation_and_reactivation(api_client, temp_database):
    rule = create_rule(api_client)

    generate(api_client, "2028-01-01", "2028-01-31")
    before = stored_parcels(temp_database)

    api_client.patch(f"/recurring/{rule['id']}/deactivate")

    assert generate(api_client) == NOTHING_GENERATED
    assert stored_parcels(temp_database) == before

    api_client.put(
        f"/recurring/{rule['id']}",
        json={**BASE_RULE, "active": True},
    )

    result = generate(api_client)

    assert (result["generated_count"], result["skipped_count"]) == (2, 1)
    assert due_dates(result) == ["2028-02-29", "2028-03-31"]
    assert stored_parcels(temp_database)[0] == before[0]


# G7 - rules without an end date

def test_rule_without_end_date(api_client):
    create_rule(api_client, end_date=None)

    result = generate(api_client, "2028-01-01", "2028-06-30")

    assert due_dates(result) == [
        "2028-01-31", "2028-02-29", "2028-03-31",
        "2028-04-30", "2028-05-31", "2028-06-30",
    ]


# G8 - validity edges

@pytest.mark.parametrize(
    ("due_day", "start_date", "end_date", "expected"),
    [
        pytest.param(
            10, "2028-01-15", "2028-03-05",
            ["2028-02-10"],
            id="due-day-outside-edges",
        ),
        pytest.param(
            15, "2028-01-15", "2028-03-15",
            ["2028-01-15", "2028-02-15", "2028-03-15"],
            id="due-day-on-edges",
        ),
    ],
)
def test_validity_edges(api_client, due_day, start_date, end_date, expected):
    create_rule(
        api_client,
        due_day=due_day,
        start_date=start_date,
        end_date=end_date,
    )

    result = generate(api_client)

    assert due_dates(result) == expected
    assert result["skipped_count"] == 0


# G9 - invalid input

@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"start_date": "2028-03-31", "end_date": "2028-01-01"}, id="inverted"),
        pytest.param({"start_date": "2028-01-01"}, id="missing-end"),
        pytest.param({"end_date": "2028-03-31"}, id="missing-start"),
        pytest.param({"start_date": "2028-01-01", "end_date": None}, id="null-end"),
        pytest.param({**BASE_PERIOD, "recurring_id": 1}, id="extra-field"),
        pytest.param({"start_date": "2028-02-30", "end_date": "2028-03-31"}, id="invalid-date"),
        pytest.param({"start_date": "janeiro", "end_date": "2028-03-31"}, id="text"),
        pytest.param({"start_date": "9999-12-01", "end_date": "10000-01-31"}, id="beyond-date-max"),
        pytest.param({}, id="empty-body"),
    ],
)
def test_invalid_generation_request(api_client, temp_database, payload):
    create_rule(api_client)

    response = api_client.post("/recurring/generate", json=payload)

    assert response.status_code == 422
    assert stored_parcels(temp_database) == []


# G10 - atomicity and rollback

@pytest.mark.parametrize(
    "error",
    [
        pytest.param(RuntimeError("simulated failure"), id="unexpected-error"),
        pytest.param(sqlite3.IntegrityError("simulated failure"), id="database-error"),
    ],
)
def test_failure_rolls_back_whole_generation(
    api_client,
    temp_database,
    monkeypatch,
    error,
):
    create_rule(api_client)

    original_create_occurrence = RecurringRepository.create_occurrence
    calls = []

    def fail_on_second_call(self, *args, **kwargs):
        calls.append(args)

        if len(calls) == 2:
            raise error

        return original_create_occurrence(self, *args, **kwargs)

    monkeypatch.setattr(
        RecurringRepository,
        "create_occurrence",
        fail_on_second_call,
    )

    if isinstance(error, sqlite3.Error):
        response = api_client.post("/recurring/generate", json=BASE_PERIOD)

        assert response.status_code == 500
        assert response.json() == {
            "detail": "An unexpected database error occurred."
        }
    else:
        with pytest.raises(RuntimeError, match="simulated failure"):
            api_client.post("/recurring/generate", json=BASE_PERIOD)

    assert len(calls) == 2
    assert stored_parcels(temp_database) == []


# G11 - concurrent generations

def test_concurrent_generations(api_client, temp_database, monkeypatch):
    create_rule(api_client)

    original_find_active = RecurringRepository.find_active

    def slow_find_active(self):
        rules = original_find_active(self)

        # Widen the window between reading the rules and writing parcels.
        time.sleep(0.2)

        return rules

    monkeypatch.setattr(RecurringRepository, "find_active", slow_find_active)

    barrier = Barrier(2, timeout=10)

    def run_generation(_):
        barrier.wait()

        return api_client.post("/recurring/generate", json=BASE_PERIOD)

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(run_generation, range(2)))

    assert [response.status_code for response in responses] == [200, 200]

    counts = sorted(
        (
            response.json()["generated_count"],
            response.json()["skipped_count"],
        )
        for response in responses
    )

    assert counts == [(0, 3), (3, 0)]
    assert len(stored_parcels(temp_database)) == 3


# G12 - existing parcels are preserved after rule changes

def test_rule_changes_preserve_generated_parcels(api_client, temp_database):
    rule = create_rule(api_client)
    generate(api_client)
    before = stored_parcels(temp_database)

    response = api_client.put(
        f"/recurring/{rule['id']}",
        json={
            **BASE_RULE,
            "description": "Mensalidade reajustada",
            "amount_cents": 2490,
            "due_day": 10,
            "active": True,
        },
    )

    assert response.status_code == 200

    result = generate(api_client)

    assert (result["generated_count"], result["skipped_count"]) == (0, 3)
    assert stored_parcels(temp_database) == before

    response = api_client.delete(f"/transactions/{before[0]['id']}")

    assert response.status_code == 409
    assert stored_parcels(temp_database) == before


# Recurring income and response order (rule by id, then month)

def test_income_and_expense_rules(api_client):
    salary = create_rule(
        api_client,
        description="Salário",
        category="Trabalho",
        type="income",
        amount_cents=500000,
        due_day=5,
        end_date=None,
    )
    rent = create_rule(
        api_client,
        description="Aluguel",
        category="Moradia",
        type="expense",
        amount_cents=150000,
        due_day=10,
        end_date=None,
    )

    result = generate(api_client, "2028-01-01", "2028-02-29")

    assert result["generated_count"] == 4

    assert [
        (
            transaction["recurring_transaction_id"],
            transaction["description"],
            transaction["category"],
            transaction["type"],
            transaction["amount_cents"],
            transaction["due_date"],
        )
        for transaction in result["transactions"]
    ] == [
        (salary["id"], "Salário", "Trabalho", "income", 500000, "2028-01-05"),
        (salary["id"], "Salário", "Trabalho", "income", 500000, "2028-02-05"),
        (rent["id"], "Aluguel", "Moradia", "expense", 150000, "2028-01-10"),
        (rent["id"], "Aluguel", "Moradia", "expense", 150000, "2028-02-10"),
    ]
