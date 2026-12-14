"""Input validation tests for ISO civil dates and NUL-free text across FinCore endpoints."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

VALID_TRANSACTION = {
    "description": "Aluguel mensal",
    "category": "Moradia",
    "type": "expense",
    "amount_cents": 150000,
    "due_date": "2026-12-10",
}

VALID_RECURRING_CREATE = {
    "description": "Assinatura internet",
    "category": "Utilidades",
    "type": "expense",
    "amount_cents": 12000,
    "due_day": 10,
    "start_date": "2026-12-01",
    "end_date": "2027-06-01",
}

VALID_RECURRING_UPDATE = {
    **VALID_RECURRING_CREATE,
    "active": True,
}

VALID_GENERATE = {
    "start_date": "2026-12-01",
    "end_date": "2026-12-31",
}

VALID_SETTLE = {
    "settlement_date": "2026-12-10",
}

VALID_PERIOD_PARAMS = {
    "start_date": "2026-12-01",
    "end_date": "2026-12-31",
}

BAD_DATES = [
    pytest.param(0, id="num-int-zero"),
    pytest.param("1765324800", id="num-str-timestamp"),
    pytest.param(1.5, id="num-float"),
    pytest.param("2026/12/10", id="non-iso-slashes"),
    pytest.param("2026-1-5", id="non-iso-unpadded"),
    pytest.param("2026-12-10\n", id="non-iso-trailing-newline"),
    pytest.param("２０２６-１２-１０", id="non-iso-fullwidth-digits"),
    pytest.param("2026-12-10T00:00:00", id="with-time-iso"),
]

NUL_VALUES = [
    pytest.param("\x00", id="nul-only"),
    pytest.param("\x00 ", id="nul-trailing-space"),
    pytest.param("Moradia\x00fixa", id="nul-middle"),
    pytest.param("Moradia\x00", id="nul-end"),
]


def create_transaction(
    client: TestClient,
    overrides: dict[str, object] | None = None,
) -> int:
    payload = {**VALID_TRANSACTION, **(overrides or {})}
    response = client.post("/transactions", json=payload)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_recurring(
    client: TestClient,
    overrides: dict[str, object] | None = None,
) -> int:
    payload = {**VALID_RECURRING_CREATE, **(overrides or {})}
    response = client.post("/recurring", json=payload)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def assert_rejected(response, field: str) -> None:
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert field in detail[0]["loc"], detail


def snapshot_transactions(client: TestClient, transaction_id: int | None = None) -> tuple:
    listing = client.get("/transactions").json()
    item = (
        client.get(f"/transactions/{transaction_id}").json()
        if transaction_id is not None
        else None
    )
    return (listing, item)


def snapshot_recurring(client: TestClient, recurring_id: int | None = None) -> tuple:
    listing = client.get("/recurring").json()
    item = (
        client.get(f"/recurring/{recurring_id}").json()
        if recurring_id is not None
        else None
    )
    return (listing, item)


BODY_DATE_TARGETS: list[
    tuple[str, Callable[[TestClient], str], dict[str, object], str]
] = [
    pytest.param(
        "post",
        lambda c: "/transactions",
        VALID_TRANSACTION,
        "due_date",
        id="transactions-create-due_date",
    ),
    pytest.param(
        "put",
        lambda c: f"/transactions/{create_transaction(c)}",
        VALID_TRANSACTION,
        "due_date",
        id="transactions-update-due_date",
    ),
    pytest.param(
        "patch",
        lambda c: f"/transactions/{create_transaction(c)}/settle",
        VALID_SETTLE,
        "settlement_date",
        id="transactions-settle-settlement_date",
    ),
    pytest.param(
        "post",
        lambda c: "/recurring",
        VALID_RECURRING_CREATE,
        "start_date",
        id="recurring-create-start_date",
    ),
    pytest.param(
        "post",
        lambda c: "/recurring",
        VALID_RECURRING_CREATE,
        "end_date",
        id="recurring-create-end_date",
    ),
    pytest.param(
        "put",
        lambda c: f"/recurring/{create_recurring(c)}",
        VALID_RECURRING_UPDATE,
        "start_date",
        id="recurring-update-start_date",
    ),
    pytest.param(
        "put",
        lambda c: f"/recurring/{create_recurring(c)}",
        VALID_RECURRING_UPDATE,
        "end_date",
        id="recurring-update-end_date",
    ),
    pytest.param(
        "post",
        lambda c: "/recurring/generate",
        VALID_GENERATE,
        "start_date",
        id="recurring-generate-start_date",
    ),
    pytest.param(
        "post",
        lambda c: "/recurring/generate",
        VALID_GENERATE,
        "end_date",
        id="recurring-generate-end_date",
    ),
]


QUERY_DATE_TARGETS: list[tuple[str, dict[str, str], str]] = [
    pytest.param("/cash-flow", VALID_PERIOD_PARAMS, "start_date", id="cash-flow-start_date"),
    pytest.param("/cash-flow", VALID_PERIOD_PARAMS, "end_date", id="cash-flow-end_date"),
    pytest.param("/reports", VALID_PERIOD_PARAMS, "start_date", id="reports-start_date"),
    pytest.param("/reports", VALID_PERIOD_PARAMS, "end_date", id="reports-end_date"),
    pytest.param(
        "/reports/export/csv",
        VALID_PERIOD_PARAMS,
        "start_date",
        id="export-csv-start_date",
    ),
    pytest.param(
        "/reports/export/csv",
        VALID_PERIOD_PARAMS,
        "end_date",
        id="export-csv-end_date",
    ),
    pytest.param(
        "/reports/export/pdf",
        VALID_PERIOD_PARAMS,
        "start_date",
        id="export-pdf-start_date",
    ),
    pytest.param(
        "/reports/export/pdf",
        VALID_PERIOD_PARAMS,
        "end_date",
        id="export-pdf-end_date",
    ),
    pytest.param("/accounts/payable", {}, "reference_date", id="accounts-payable-reference_date"),
    pytest.param(
        "/accounts/receivable",
        {},
        "reference_date",
        id="accounts-receivable-reference_date",
    ),
    pytest.param("/accounts/overdue", {}, "reference_date", id="accounts-overdue-reference_date"),
    pytest.param("/accounts/settled", {}, "reference_date", id="accounts-settled-reference_date"),
]


BODY_NUL_TARGETS: list[
    tuple[str, Callable[[TestClient], str], dict[str, object], str]
] = [
    pytest.param(
        "post",
        lambda c: "/transactions",
        VALID_TRANSACTION,
        "description",
        id="transactions-create-description",
    ),
    pytest.param(
        "post",
        lambda c: "/transactions",
        VALID_TRANSACTION,
        "category",
        id="transactions-create-category",
    ),
    pytest.param(
        "put",
        lambda c: f"/transactions/{create_transaction(c)}",
        VALID_TRANSACTION,
        "description",
        id="transactions-update-description",
    ),
    pytest.param(
        "put",
        lambda c: f"/transactions/{create_transaction(c)}",
        VALID_TRANSACTION,
        "category",
        id="transactions-update-category",
    ),
    pytest.param(
        "post",
        lambda c: "/recurring",
        VALID_RECURRING_CREATE,
        "description",
        id="recurring-create-description",
    ),
    pytest.param(
        "post",
        lambda c: "/recurring",
        VALID_RECURRING_CREATE,
        "category",
        id="recurring-create-category",
    ),
    pytest.param(
        "put",
        lambda c: f"/recurring/{create_recurring(c)}",
        VALID_RECURRING_UPDATE,
        "description",
        id="recurring-update-description",
    ),
    pytest.param(
        "put",
        lambda c: f"/recurring/{create_recurring(c)}",
        VALID_RECURRING_UPDATE,
        "category",
        id="recurring-update-category",
    ),
]


QUERY_NUL_PATHS = [
    pytest.param("/cash-flow", id="cash-flow"),
    pytest.param("/reports", id="reports"),
    pytest.param("/reports/export/csv", id="export-csv"),
    pytest.param("/reports/export/pdf", id="export-pdf"),
]


@pytest.mark.parametrize("value", BAD_DATES)
@pytest.mark.parametrize("method, path_for, base_payload, field", BODY_DATE_TARGETS)
def test_rejects_invalid_date_in_body(
    api_client: TestClient,
    method: str,
    path_for: Callable[[TestClient], str],
    base_payload: dict[str, object],
    field: str,
    value: object,
) -> None:
    path = path_for(api_client)
    response = api_client.request(method, path, json={**base_payload, field: value})
    assert_rejected(response, field)


@pytest.mark.parametrize("value", BAD_DATES)
@pytest.mark.parametrize("path, base_params, field", QUERY_DATE_TARGETS)
def test_rejects_invalid_date_in_query(
    api_client: TestClient,
    path: str,
    base_params: dict[str, str],
    field: str,
    value: object,
) -> None:
    params = {**base_params, field: str(value)}
    response = api_client.get(path, params=params)
    assert_rejected(response, field)


@pytest.mark.parametrize("value", NUL_VALUES)
@pytest.mark.parametrize("method, path_for, base_payload, field", BODY_NUL_TARGETS)
def test_rejects_nul_in_body_text(
    api_client: TestClient,
    method: str,
    path_for: Callable[[TestClient], str],
    base_payload: dict[str, object],
    field: str,
    value: str,
) -> None:
    path = path_for(api_client)
    response = api_client.request(method, path, json={**base_payload, field: value})
    assert_rejected(response, field)


@pytest.mark.parametrize("value", NUL_VALUES)
@pytest.mark.parametrize("path", QUERY_NUL_PATHS)
def test_rejects_nul_in_query_category_filter(
    api_client: TestClient,
    path: str,
    value: str,
) -> None:
    params = {**VALID_PERIOD_PARAMS, "category": value}
    response = api_client.get(path, params=params)
    assert_rejected(response, "category")


@pytest.mark.parametrize(
    "bad_payload",
    [
        pytest.param({**VALID_TRANSACTION, "due_date": "2026/12/10"}, id="bad-date"),
        pytest.param({**VALID_TRANSACTION, "description": "Aluguel\x00"}, id="nul-text"),
    ],
)
def test_invalid_transaction_update_preserves_record(
    api_client: TestClient,
    bad_payload: dict[str, object],
) -> None:
    transaction_id = create_transaction(api_client)
    before = snapshot_transactions(api_client, transaction_id)

    response = api_client.put(f"/transactions/{transaction_id}", json=bad_payload)
    assert response.status_code == 422

    after = snapshot_transactions(api_client, transaction_id)
    assert after == before


@pytest.mark.parametrize(
    "bad_payload",
    [
        pytest.param({**VALID_RECURRING_UPDATE, "start_date": "2026-12-10T00:00:00"}, id="bad-date"),
        pytest.param({**VALID_RECURRING_UPDATE, "category": "Utilidades\x00"}, id="nul-text"),
    ],
)
def test_invalid_recurring_update_preserves_record(
    api_client: TestClient,
    bad_payload: dict[str, object],
) -> None:
    recurring_id = create_recurring(api_client)
    before = snapshot_recurring(api_client, recurring_id)

    response = api_client.put(f"/recurring/{recurring_id}", json=bad_payload)
    assert response.status_code == 422

    after = snapshot_recurring(api_client, recurring_id)
    assert after == before


def test_invalid_settle_preserves_pending_transaction(api_client: TestClient) -> None:
    transaction_id = create_transaction(api_client)
    before = snapshot_transactions(api_client, transaction_id)

    response = api_client.patch(
        f"/transactions/{transaction_id}/settle",
        json={"settlement_date": "10/12/2026"},
    )
    assert_rejected(response, "settlement_date")

    after = snapshot_transactions(api_client, transaction_id)
    assert after == before
    assert after[1]["status"] == "pending"
    assert after[1]["settlement_date"] is None


def test_invalid_creates_preserve_existing_listings(api_client: TestClient) -> None:
    tx_id = create_transaction(api_client)
    rec_id = create_recurring(api_client)
    tx_before = snapshot_transactions(api_client, tx_id)
    rec_before = snapshot_recurring(api_client, rec_id)

    bad_tx = api_client.post(
        "/transactions",
        json={**VALID_TRANSACTION, "due_date": "2026-12-10T00:00:00"},
    )
    assert bad_tx.status_code == 422

    bad_rec = api_client.post(
        "/recurring",
        json={**VALID_RECURRING_CREATE, "description": "Plano\x00"},
    )
    assert bad_rec.status_code == 422

    assert snapshot_transactions(api_client, tx_id) == tx_before
    assert snapshot_recurring(api_client, rec_id) == rec_before


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({**VALID_RECURRING_CREATE, "end_date": None}, id="end_date-null"),
        pytest.param(
            {k: v for k, v in VALID_RECURRING_CREATE.items() if k != "end_date"},
            id="end_date-absent",
        ),
    ],
)
def test_optional_end_date_accepted_on_recurring_create(
    api_client: TestClient,
    payload: dict[str, object],
) -> None:
    response = api_client.post("/recurring", json=payload)
    assert response.status_code == 201, response.text
    assert response.json()["end_date"] is None


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({**VALID_RECURRING_UPDATE, "end_date": None}, id="end_date-null"),
        pytest.param(
            {k: v for k, v in VALID_RECURRING_UPDATE.items() if k != "end_date"},
            id="end_date-absent",
        ),
    ],
)
def test_optional_end_date_accepted_on_recurring_update(
    api_client: TestClient,
    payload: dict[str, object],
) -> None:
    recurring_id = create_recurring(api_client)
    response = api_client.put(f"/recurring/{recurring_id}", json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["end_date"] is None


@pytest.mark.parametrize(
    "path",
    [
        pytest.param("/accounts/payable", id="payable"),
        pytest.param("/accounts/receivable", id="receivable"),
        pytest.param("/accounts/overdue", id="overdue"),
        pytest.param("/accounts/settled", id="settled"),
    ],
)
def test_optional_reference_date_absent_returns_200(
    api_client: TestClient,
    path: str,
) -> None:
    response = api_client.get(path)
    assert response.status_code == 200, response.text


@pytest.mark.parametrize("path", ["/cash-flow", "/reports"])
def test_category_filter_absent_and_trimmed_control(
    api_client: TestClient,
    path: str,
) -> None:
    create_transaction(api_client, {"category": "Moradia", "due_date": "2026-12-10"})

    absent_resp = api_client.get(path, params=VALID_PERIOD_PARAMS)
    assert absent_resp.status_code == 200, absent_resp.text
    assert absent_resp.json()["category"] is None

    trimmed_resp = api_client.get(
        path,
        params={**VALID_PERIOD_PARAMS, "category": "  Moradia  "},
    )
    assert trimmed_resp.status_code == 200, trimmed_resp.text
    assert trimmed_resp.json()["category"] == "Moradia"


@pytest.mark.parametrize("category_param", [None, "Moradia", "  Moradia  "])
def test_exports_valid_csv_and_pdf(
    api_client: TestClient,
    category_param: str | None,
) -> None:
    create_transaction(
        api_client,
        {"category": "Moradia", "due_date": "2026-12-10", "amount_cents": 150000},
    )
    params = dict(VALID_PERIOD_PARAMS)
    if category_param is not None:
        params["category"] = category_param

    csv_resp = api_client.get("/reports/export/csv", params=params)
    assert csv_resp.status_code == 200, csv_resp.text
    assert csv_resp.headers["content-type"].startswith("text/csv")
    csv_text = csv_resp.content.decode("utf-8-sig")
    assert "Moradia" in csv_text
    assert "1.500,00" in csv_text

    pdf_resp = api_client.get("/reports/export/pdf", params=params)
    assert pdf_resp.status_code == 200, pdf_resp.text
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert pdf_resp.content.startswith(b"%PDF")


@pytest.mark.parametrize("path", ["/reports/export/csv", "/reports/export/pdf"])
@pytest.mark.parametrize(
    "bad_params",
    [
        pytest.param(
            {"start_date": "2026-12-10T00:00:00", "end_date": "2026-12-31"},
            id="invalid-start_date",
        ),
        pytest.param(
            {**VALID_PERIOD_PARAMS, "category": "Moradia\x00"},
            id="nul-category",
        ),
    ],
)
def test_exports_invalid_inputs_return_422_without_file(
    api_client: TestClient,
    path: str,
    bad_params: dict[str, str],
) -> None:
    response = api_client.get(path, params=bad_params)
    assert response.status_code == 422, response.text
    assert "content-disposition" not in response.headers
