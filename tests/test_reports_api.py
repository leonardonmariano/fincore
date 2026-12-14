"""Cash flow and financial reports (GET /cash-flow and GET /reports).

Rules under test:
- settled transactions count by settlement date (realized values);
- pending transactions count by due date (pending values);
- cancelled transactions are never counted;
- amounts are integer cents, summed without overflow.
"""

import pytest

from app.schemas.transaction import MAX_AMOUNT_CENTS


JANUARY = {"start_date": "2028-01-01", "end_date": "2028-01-31"}

FEBRUARY = {"start_date": "2028-02-01", "end_date": "2028-02-29"}

ZERO = {
    "realized_income_cents": 0,
    "realized_expense_cents": 0,
    "realized_balance_cents": 0,
    "pending_income_cents": 0,
    "pending_expense_cents": 0,
    "projected_balance_cents": 0,
}


def create_transaction(
    api,
    *,
    type="expense",
    amount_cents=10000,
    due_date="2028-01-15",
    category="Moradia",
    description="Lançamento",
):
    response = api.post(
        "/transactions",
        json={
            "description": description,
            "category": category,
            "type": type,
            "amount_cents": amount_cents,
            "due_date": due_date,
        },
    )

    assert response.status_code == 201

    return response.json()


def settle(api, transaction, settlement_date):
    response = api.patch(
        f"/transactions/{transaction['id']}/settle",
        json={"settlement_date": settlement_date},
    )

    assert response.status_code == 200


def cancel(api, transaction):
    response = api.patch(f"/transactions/{transaction['id']}/cancel")

    assert response.status_code == 200


def get_cash_flow(api, period=JANUARY, **params):
    response = api.get("/cash-flow", params={**period, **params})

    assert response.status_code == 200, response.text

    return response.json()


def get_report(api, period=JANUARY, **params):
    response = api.get("/reports", params={**period, **params})

    assert response.status_code == 200, response.text

    return response.json()


def summary_of(cash_flow):
    return {field: cash_flow[field] for field in ZERO}


# Empty database and periods without movements

def test_empty_database(api_client):
    assert get_cash_flow(api_client) == {
        **JANUARY,
        "category": None,
        **ZERO,
    }

    assert get_report(api_client) == {
        **JANUARY,
        "category": None,
        "categories": [],
        "totals": ZERO,
    }


def test_period_without_movements(api_client):
    create_transaction(api_client, due_date="2028-03-10")

    assert summary_of(get_cash_flow(api_client)) == ZERO
    assert get_report(api_client)["categories"] == []


# Income only, expenses only, combined and negative balances

def test_only_income(api_client):
    salary = create_transaction(
        api_client,
        type="income",
        amount_cents=500000,
        due_date="2028-01-05",
        category="Salário",
    )
    settle(api_client, salary, "2028-01-05")

    create_transaction(
        api_client,
        type="income",
        amount_cents=120000,
        due_date="2028-01-20",
        category="Vendas",
    )

    assert summary_of(get_cash_flow(api_client)) == {
        "realized_income_cents": 500000,
        "realized_expense_cents": 0,
        "realized_balance_cents": 500000,
        "pending_income_cents": 120000,
        "pending_expense_cents": 0,
        "projected_balance_cents": 620000,
    }


def test_only_expenses(api_client):
    rent = create_transaction(api_client, amount_cents=150000)
    settle(api_client, rent, "2028-01-10")

    create_transaction(api_client, amount_cents=35000, due_date="2028-01-25")

    assert summary_of(get_cash_flow(api_client)) == {
        "realized_income_cents": 0,
        "realized_expense_cents": 150000,
        "realized_balance_cents": -150000,
        "pending_income_cents": 0,
        "pending_expense_cents": 35000,
        "projected_balance_cents": -185000,
    }


def test_income_and_expenses_combined(api_client):
    salary = create_transaction(
        api_client,
        type="income",
        amount_cents=500000,
        due_date="2028-01-05",
        category="Salário",
    )
    settle(api_client, salary, "2028-01-05")

    create_transaction(
        api_client,
        type="income",
        amount_cents=70000,
        due_date="2028-01-28",
        category="Vendas",
    )

    rent = create_transaction(api_client, amount_cents=180000)
    settle(api_client, rent, "2028-01-12")

    create_transaction(api_client, amount_cents=45000, due_date="2028-01-30")

    assert summary_of(get_cash_flow(api_client)) == {
        "realized_income_cents": 500000,
        "realized_expense_cents": 180000,
        "realized_balance_cents": 320000,
        "pending_income_cents": 70000,
        "pending_expense_cents": 45000,
        "projected_balance_cents": 345000,
    }


def test_negative_balances(api_client):
    income = create_transaction(
        api_client,
        type="income",
        amount_cents=100000,
        category="Vendas",
    )
    settle(api_client, income, "2028-01-15")

    expense = create_transaction(api_client, amount_cents=250000)
    settle(api_client, expense, "2028-01-15")

    create_transaction(
        api_client,
        type="income",
        amount_cents=50000,
        category="Vendas",
    )
    create_transaction(api_client, amount_cents=30000)

    assert summary_of(get_cash_flow(api_client)) == {
        "realized_income_cents": 100000,
        "realized_expense_cents": 250000,
        "realized_balance_cents": -150000,
        "pending_income_cents": 50000,
        "pending_expense_cents": 30000,
        "projected_balance_cents": -130000,
    }


# Pending, settled and cancelled transactions; due date vs. settlement date

def test_pending_transactions_count_by_due_date(api_client):
    create_transaction(api_client, amount_cents=10000, due_date="2028-01-31")

    assert summary_of(get_cash_flow(api_client, JANUARY)) == {
        **ZERO,
        "pending_expense_cents": 10000,
        "projected_balance_cents": -10000,
    }
    assert summary_of(get_cash_flow(api_client, FEBRUARY)) == ZERO


def test_settled_transactions_count_by_settlement_date(api_client):
    late_payment = create_transaction(
        api_client,
        amount_cents=10000,
        due_date="2028-01-31",
    )
    settle(api_client, late_payment, "2028-02-05")

    early_receipt = create_transaction(
        api_client,
        type="income",
        amount_cents=20000,
        due_date="2028-02-10",
        category="Vendas",
    )
    settle(api_client, early_receipt, "2028-01-25")

    assert summary_of(get_cash_flow(api_client, JANUARY)) == {
        **ZERO,
        "realized_income_cents": 20000,
        "realized_balance_cents": 20000,
        "projected_balance_cents": 20000,
    }

    assert summary_of(get_cash_flow(api_client, FEBRUARY)) == {
        **ZERO,
        "realized_expense_cents": 10000,
        "realized_balance_cents": -10000,
        "projected_balance_cents": -10000,
    }


def test_cancelled_transactions_are_excluded(api_client):
    cancelled = create_transaction(api_client, amount_cents=99999)
    cancel(api_client, cancelled)

    create_transaction(
        api_client,
        type="income",
        amount_cents=5000,
        category="Vendas",
    )

    expected = {
        **ZERO,
        "pending_income_cents": 5000,
        "projected_balance_cents": 5000,
    }

    assert summary_of(get_cash_flow(api_client)) == expected

    report = get_report(api_client)

    assert [item["category"] for item in report["categories"]] == ["Vendas"]
    assert report["totals"] == expected

    assert summary_of(get_cash_flow(api_client, category="Moradia")) == ZERO


# Period and category filters

def test_period_limits_are_inclusive(api_client):
    for due_date, amount in [
        ("2027-12-31", 100),
        ("2028-01-01", 200),
        ("2028-01-31", 400),
        ("2028-02-01", 800),
    ]:
        create_transaction(api_client, amount_cents=amount, due_date=due_date)

    for settlement_date, amount in [
        ("2027-12-31", 1000),
        ("2028-01-01", 2000),
        ("2028-01-31", 4000),
        ("2028-02-01", 8000),
    ]:
        income = create_transaction(
            api_client,
            type="income",
            amount_cents=amount,
            category="Vendas",
        )
        settle(api_client, income, settlement_date)

    january = get_cash_flow(api_client, JANUARY)

    assert january["pending_expense_cents"] == 600
    assert january["realized_income_cents"] == 6000

    single_day = get_cash_flow(
        api_client,
        {"start_date": "2028-01-31", "end_date": "2028-01-31"},
    )

    assert single_day["pending_expense_cents"] == 400
    assert single_day["realized_income_cents"] == 4000


def create_categorized_movements(api):
    rent = create_transaction(api, amount_cents=150000, category="Moradia")
    settle(api, rent, "2028-01-10")

    create_transaction(
        api,
        amount_cents=30000,
        due_date="2028-01-20",
        category="Moradia",
    )

    salary = create_transaction(
        api,
        type="income",
        amount_cents=500000,
        due_date="2028-01-05",
        category="Salário",
    )
    settle(api, salary, "2028-01-05")

    create_transaction(
        api,
        amount_cents=8000,
        due_date="2028-01-22",
        category="Lazer",
    )


MORADIA = {
    "realized_income_cents": 0,
    "realized_expense_cents": 150000,
    "realized_balance_cents": -150000,
    "pending_income_cents": 0,
    "pending_expense_cents": 30000,
    "projected_balance_cents": -180000,
}


def test_category_filter(api_client):
    create_categorized_movements(api_client)

    cash_flow = get_cash_flow(api_client, category="Moradia")

    assert cash_flow == {**JANUARY, "category": "Moradia", **MORADIA}

    trimmed = get_cash_flow(api_client, category="  Moradia  ")

    assert trimmed["category"] == "Moradia"
    assert summary_of(trimmed) == MORADIA

    assert summary_of(get_cash_flow(api_client, category="moradia")) == ZERO
    assert summary_of(get_cash_flow(api_client, category="Inexistente")) == ZERO

    assert get_report(api_client, category="Moradia") == {
        **JANUARY,
        "category": "Moradia",
        "categories": [{"category": "Moradia", **MORADIA}],
        "totals": MORADIA,
    }


def test_report_groups_by_category(api_client):
    create_categorized_movements(api_client)

    report = get_report(api_client)

    assert report["categories"] == [
        {
            "category": "Lazer",
            **ZERO,
            "pending_expense_cents": 8000,
            "projected_balance_cents": -8000,
        },
        {"category": "Moradia", **MORADIA},
        {
            "category": "Salário",
            **ZERO,
            "realized_income_cents": 500000,
            "realized_balance_cents": 500000,
            "projected_balance_cents": 500000,
        },
    ]

    assert report["totals"] == {
        "realized_income_cents": 500000,
        "realized_expense_cents": 150000,
        "realized_balance_cents": 350000,
        "pending_income_cents": 0,
        "pending_expense_cents": 38000,
        "projected_balance_cents": 312000,
    }

    for field in ZERO:
        assert report["totals"][field] == sum(
            item[field] for item in report["categories"]
        )

    assert report["totals"] == summary_of(get_cash_flow(api_client))


# Monetary limits and precision

def test_totals_beyond_the_largest_transaction(api_client):
    for _ in range(2):
        income = create_transaction(
            api_client,
            type="income",
            amount_cents=MAX_AMOUNT_CENTS,
            category="Investimentos",
        )
        settle(api_client, income, "2028-01-15")

    create_transaction(
        api_client,
        amount_cents=MAX_AMOUNT_CENTS,
        category="Investimentos",
    )

    expected = {
        "realized_income_cents": 2 * MAX_AMOUNT_CENTS,
        "realized_expense_cents": 0,
        "realized_balance_cents": 2 * MAX_AMOUNT_CENTS,
        "pending_income_cents": 0,
        "pending_expense_cents": MAX_AMOUNT_CENTS,
        "projected_balance_cents": MAX_AMOUNT_CENTS,
    }

    assert summary_of(get_cash_flow(api_client)) == expected

    report = get_report(api_client)

    assert report["totals"] == expected
    assert report["categories"] == [{"category": "Investimentos", **expected}]


def test_cent_precision(api_client):
    income = create_transaction(
        api_client,
        type="income",
        amount_cents=100001,
        category="Vendas",
    )
    settle(api_client, income, "2028-01-10")

    expense = create_transaction(api_client, amount_cents=99999)
    settle(api_client, expense, "2028-01-10")

    for amount in (10, 20):
        create_transaction(
            api_client,
            type="income",
            amount_cents=amount,
            category="Vendas",
        )

    create_transaction(api_client, amount_cents=1)

    assert summary_of(get_cash_flow(api_client)) == {
        "realized_income_cents": 100001,
        "realized_expense_cents": 99999,
        "realized_balance_cents": 2,
        "pending_income_cents": 30,
        "pending_expense_cents": 1,
        "projected_balance_cents": 31,
    }


# Integration with recurring parcels

def test_recurring_parcels_are_included(api_client):
    response = api_client.post(
        "/recurring",
        json={
            "description": "Mensalidade",
            "category": "Estudo",
            "type": "expense",
            "amount_cents": 1990,
            "due_day": 31,
            "start_date": "2028-01-01",
            "end_date": "2028-03-31",
        },
    )

    assert response.status_code == 201

    response = api_client.post(
        "/recurring/generate",
        json={"start_date": "2028-01-01", "end_date": "2028-03-31"},
    )

    assert response.status_code == 200

    january_parcel = response.json()["transactions"][0]
    settle(api_client, january_parcel, "2028-02-02")

    assert summary_of(get_cash_flow(api_client, JANUARY)) == ZERO

    assert summary_of(get_cash_flow(api_client, FEBRUARY)) == {
        **ZERO,
        "realized_expense_cents": 1990,
        "realized_balance_cents": -1990,
        "pending_expense_cents": 1990,
        "projected_balance_cents": -3980,
    }


# Invalid queries

@pytest.mark.parametrize("endpoint", ["/cash-flow", "/reports"])
@pytest.mark.parametrize(
    "params",
    [
        pytest.param({}, id="no-period"),
        pytest.param({"start_date": "2028-01-01"}, id="missing-end"),
        pytest.param({"end_date": "2028-01-31"}, id="missing-start"),
        pytest.param({"start_date": "2028-01-31", "end_date": "2028-01-01"}, id="inverted"),
        pytest.param({"start_date": "2028-02-30", "end_date": "2028-03-31"}, id="invalid-date"),
        pytest.param({"start_date": "janeiro", "end_date": "2028-01-31"}, id="text-date"),
        pytest.param({**JANUARY, "category": "   "}, id="blank-category"),
        pytest.param({**JANUARY, "category": "x" * 101}, id="long-category"),
        pytest.param({**JANUARY, "type": "income"}, id="unknown-parameter"),
    ],
)
def test_invalid_query(api_client, endpoint, params):
    response = api_client.get(endpoint, params=params)

    assert response.status_code == 422
