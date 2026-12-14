"""Acceptance tests for GET /reports/export/csv and /reports/export/pdf.

Every export must show exactly the /reports result for the same
filters. The expected text is built here, independently, from that
JSON. PDF text is read with pypdfium2 (requirements-dev.txt), so any
PDF generator that satisfies the contract passes.
"""

import csv
import io
import re

import pytest


MAX_AMOUNT_CENTS = 2**63 - 1
MONTH = {"start_date": "2026-12-01", "end_date": "2026-12-31"}

CSV_HEADER = [
    "Categoria",
    "Receitas recebidas (R$)",
    "Despesas pagas (R$)",
    "Saldo realizado (R$)",
    "A receber (R$)",
    "A pagar (R$)",
    "Saldo projetado (R$)",
]
AMOUNT_FIELDS = [
    "realized_income_cents",
    "realized_expense_cents",
    "realized_balance_cents",
    "pending_income_cents",
    "pending_expense_cents",
    "projected_balance_cents",
]
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

QUERIES = [
    pytest.param(MONTH, id="month"),
    pytest.param({**MONTH, "category": "Moradia"}, id="category"),
    pytest.param(
        {"start_date": "2026-12-01", "end_date": "2026-12-09"},
        id="part-of-month",
    ),
    pytest.param(
        {"start_date": "0001-01-01", "end_date": "9999-12-31"},
        id="all-dates",
    ),
    pytest.param(
        {"start_date": "2030-01-01", "end_date": "2030-01-31"},
        id="empty",
    ),
]


@pytest.fixture
def client(api_client):
    return api_client


def add(client, description, category, kind, amount, due,
        settled=None, cancelled=False):
    response = client.post(
        "/transactions",
        json={
            "description": description,
            "category": category,
            "type": kind,
            "amount_cents": amount,
            "due_date": due,
        },
    )

    assert response.status_code == 201

    transaction_id = response.json()["id"]

    if settled:
        assert client.patch(
            f"/transactions/{transaction_id}/settle",
            json={"settlement_date": settled},
        ).status_code == 200

    if cancelled:
        assert client.patch(
            f"/transactions/{transaction_id}/cancel"
        ).status_code == 200


@pytest.fixture
def seeded(client):
    add(client, "Bônus", "Salário", "income", 200000,
        "2026-11-20", settled="2026-11-20")
    add(client, "Salário", "Salário", "income", 500000,
        "2026-12-05", settled="2026-12-05")
    add(client, "Aluguel", "Moradia", "expense", 180000,
        "2026-12-10", settled="2026-12-10")
    add(client, "Energia", "Moradia", "expense", 25000, "2026-12-08")
    add(client, "Internet", "Serviços", "expense", 12000, "2026-12-20")
    add(client, "Consultoria", "Serviços", "income", 90000, "2026-12-18")
    add(client, "Mercado", "Alimentação", "expense", 45000,
        "2026-12-12", cancelled=True)


def report_json(client, query):
    response = client.get("/reports", params=query)

    assert response.status_code == 200

    return response.json()


def number(cents: int) -> str:
    """Brazilian amount without float: -123456 -> '-1.234,56'."""

    reais, centavos = divmod(abs(cents), 100)
    sign = "-" if cents < 0 else ""

    return f"{sign}{reais:,}".replace(",", ".") + f",{centavos:02d}"


def money_pattern(cents: int) -> str:
    """Regex for the PDF amount, accepting '-' or '−' as minus."""

    sign = "[-−]" if cents < 0 else ""

    return sign + re.escape("R$ " + number(abs(cents)))


def neutralized(text: str) -> str:
    return "'" + text if text.startswith(FORMULA_PREFIXES) else text


def brazilian_date(value: str) -> str:
    year, month, day = value.split("-")

    return f"{day}/{month}/{year}"


# --------------------------------------------------------------------------
# CSV
# --------------------------------------------------------------------------


def csv_rows(response) -> list[list[str]]:
    body = response.content

    assert body.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM for Excel"

    text = body.decode("utf-8-sig")

    assert text.endswith("\r\n")
    assert "\n" not in text.replace("\r\n", "")

    return list(csv.reader(io.StringIO(text, newline=""), delimiter=";"))


def expected_csv(report) -> list[list[str]]:
    rows = [CSV_HEADER]

    for item in report["categories"]:
        rows.append(
            [neutralized(item["category"])]
            + [number(item[field]) for field in AMOUNT_FIELDS]
        )

    rows.append(
        ["Total do período"]
        + [number(report["totals"][field]) for field in AMOUNT_FIELDS]
    )

    return rows


def test_csv_download_headers(client, seeded):
    response = client.get("/reports/export/csv", params=MONTH)

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == (
        'attachment; filename="fincore-relatorio_2026-12-01_2026-12-31.csv"'
    )
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("query", QUERIES)
def test_csv_matches_report(client, seeded, query):
    response = client.get("/reports/export/csv", params=query)

    assert response.status_code == 200
    assert csv_rows(response) == expected_csv(report_json(client, query))


def test_csv_month_values(client, seeded):
    rows = csv_rows(client.get("/reports/export/csv", params=MONTH))

    assert rows == [
        CSV_HEADER,
        ["Moradia", "0,00", "1.800,00", "-1.800,00", "0,00",
         "250,00", "-2.050,00"],
        ["Salário", "5.000,00", "0,00", "5.000,00", "0,00",
         "0,00", "5.000,00"],
        ["Serviços", "0,00", "0,00", "0,00", "900,00",
         "120,00", "780,00"],
        ["Total do período", "5.000,00", "1.800,00", "3.200,00",
         "900,00", "370,00", "3.730,00"],
    ]


def test_csv_keeps_amounts_beyond_64_bits_exact(client):
    for day in ("2026-12-05", "2026-12-06"):
        add(client, "Aporte", "Investimentos", "income",
            MAX_AMOUNT_CENTS, day, settled=day)

    rows = csv_rows(client.get("/reports/export/csv", params=MONTH))

    assert rows[1][1] == "184.467.440.737.095.516,14"
    assert rows[-1][1] == "184.467.440.737.095.516,14"
    assert rows[-1][-1] == "184.467.440.737.095.516,14"


def test_csv_neutralizes_formulas_and_quotes_text(client):
    categories = [
        "=SOMA(1;2)",
        "+5511999999999",
        "-10",
        "@SUM(A1)",
        'Casa "nova"; reforma',
        "Normal",
    ]

    for category in categories:
        add(client, "Item", category, "expense", 1000,
            "2026-12-10", settled="2026-12-10")

    response = client.get("/reports/export/csv", params=MONTH)
    rows = csv_rows(response)
    exported = {row[0] for row in rows[1:-1]}

    assert exported == {neutralized(category) for category in categories}
    assert "'=SOMA(1;2)" in exported
    assert 'Casa "nova"; reforma' in exported
    assert "Normal" in exported

    # Computed amounts stay numeric: never prefixed.
    for row in rows[1:]:
        for cell in row[1:]:
            assert re.fullmatch(r"-?\d{1,3}(\.\d{3})*,\d{2}", cell), cell

    assert '"\'=SOMA(1;2)"' in response.content.decode("utf-8-sig")


# --------------------------------------------------------------------------
# PDF
# --------------------------------------------------------------------------


@pytest.fixture
def pdfium():
    return pytest.importorskip(
        "pypdfium2",
        reason="pypdfium2 não instalado: use requirements-dev.txt",
    )


def read_pdf(pdfium, content: bytes) -> list[dict]:
    """Text and out-of-page characters of every page."""

    assert content.startswith(b"%PDF-")
    assert content.rstrip().endswith(b"%%EOF")

    document = pdfium.PdfDocument(content)
    pages = []

    try:
        for index in range(len(document)):
            page = document[index]
            textpage = page.get_textpage()
            width, height = page.get_size()
            outside = []

            for char in range(textpage.count_chars()):
                left, bottom, right, top = textpage.get_charbox(char)

                if right - left <= 0 and top - bottom <= 0:
                    continue

                if (
                    left < -0.5
                    or bottom < -0.5
                    or right > width + 0.5
                    or top > height + 0.5
                ):
                    outside.append(textpage.get_text_range(char, 1))

            pages.append(
                {
                    "text": " ".join(textpage.get_text_range().split()),
                    "outside": outside,
                }
            )
            textpage.close()
            page.close()
    finally:
        document.close()

    return pages


def row_pattern(label: str, item) -> str:
    return re.escape(label) + "".join(
        " " + money_pattern(item[field]) for field in AMOUNT_FIELDS
    )


def assert_pdf_shows_report(pages, report):
    text = " ".join(page["text"] for page in pages)
    category = report["category"] or "Todas"

    assert "FinCore" in pages[0]["text"]
    assert "Relatório financeiro" in pages[0]["text"]
    assert (
        f"Período: {brazilian_date(report['start_date'])} a "
        f"{brazilian_date(report['end_date'])}"
    ) in pages[0]["text"]
    assert f"Categoria: {category}" in pages[0]["text"]

    for item in report["categories"]:
        assert re.search(row_pattern(item["category"], item), text), (
            item["category"]
        )

    assert re.search(row_pattern("Total do período", report["totals"]),
                     pages[-1]["text"])

    for number_, page in enumerate(pages, start=1):
        assert "FinCore" in page["text"]
        assert f"Página {number_} de {len(pages)}" in page["text"]
        assert page["outside"] == []


def test_pdf_download_headers(client, seeded, pdfium):
    response = client.get("/reports/export/pdf", params=MONTH)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == (
        'attachment; filename="fincore-relatorio_2026-12-01_2026-12-31.pdf"'
    )
    assert response.headers["cache-control"] == "no-store"
    read_pdf(pdfium, response.content)


@pytest.mark.parametrize("query", QUERIES)
def test_pdf_matches_report(client, seeded, pdfium, query):
    response = client.get("/reports/export/pdf", params=query)

    assert response.status_code == 200
    assert_pdf_shows_report(
        read_pdf(pdfium, response.content), report_json(client, query)
    )


def test_pdf_month_rows(client, seeded, pdfium):
    pages = read_pdf(
        pdfium, client.get("/reports/export/pdf", params=MONTH).content
    )
    text = " ".join(page["text"] for page in pages)

    assert re.search(
        r"Moradia R\$ 0,00 R\$ 1\.800,00 [-−]R\$ 1\.800,00 R\$ 0,00 "
        r"R\$ 250,00 [-−]R\$ 2\.050,00",
        text,
    )
    assert re.search(
        r"Total do período R\$ 5\.000,00 R\$ 1\.800,00 R\$ 3\.200,00 "
        r"R\$ 900,00 R\$ 370,00 R\$ 3\.730,00",
        text,
    )
    assert "Alimentação" not in text


def test_pdf_with_category_filter_lists_only_that_category(
    client, seeded, pdfium
):
    query = {**MONTH, "category": "Moradia"}
    pages = read_pdf(
        pdfium, client.get("/reports/export/pdf", params=query).content
    )
    text = " ".join(page["text"] for page in pages)

    assert "Categoria: Moradia" in text
    assert "Salário" not in text
    assert "Serviços" not in text


def test_pdf_spans_pages_without_losing_rows(client, pdfium):
    names = [f"Projeto {number_:03d}" for number_ in range(1, 151)]

    for index, name in enumerate(names, start=1):
        add(client, "Item", name, "expense", index * 100, "2026-12-15")

    response = client.get("/reports/export/pdf", params=MONTH)
    pages = read_pdf(pdfium, response.content)
    text = " ".join(page["text"] for page in pages)

    assert len(pages) >= 2

    for name in names:
        assert len(re.findall(re.escape(name) + r"\b", text)) == 1, name

    assert text.count("Total do período") == 1
    assert "Total do período" in pages[-1]["text"]

    for page in pages:
        assert "Relatório financeiro" in page["text"]
        assert "Categoria" in page["text"]

    assert_pdf_shows_report(pages, report_json(client, MONTH))


def test_pdf_keeps_amounts_beyond_64_bits_exact(client, pdfium):
    for day in ("2026-12-05", "2026-12-06"):
        add(client, "Aporte", "Investimentos", "income",
            MAX_AMOUNT_CENTS, day, settled=day)

    pages = read_pdf(
        pdfium, client.get("/reports/export/pdf", params=MONTH).content
    )

    assert "R$ 184.467.440.737.095.516,14" in pages[-1]["text"]
    assert_pdf_shows_report(pages, report_json(client, MONTH))


def test_pdf_shows_user_text_literally(client, pdfium):
    categories = [
        "Saúde (plano) \\ extra",
        "A <b>negrito</b> & cia",
        "Ação, pão e coração",
    ]

    for category in categories:
        add(client, "Item", category, "expense", 1000, "2026-12-10")

    pages = read_pdf(
        pdfium, client.get("/reports/export/pdf", params=MONTH).content
    )
    text = " ".join(page["text"] for page in pages)

    for category in categories:
        assert category in text

    assert_pdf_shows_report(pages, report_json(client, MONTH))


def test_pdf_wraps_long_names_without_cutting(client, pdfium):
    name = (
        "Manutenção preventiva dos equipamentos de refrigeração "
        "da unidade central de distribuição"
    )[:100]
    add(client, "Item", name, "expense", 1000, "2026-12-10")

    pages = read_pdf(
        pdfium, client.get("/reports/export/pdf", params=MONTH).content
    )
    compact = "".join("".join(page["text"] for page in pages).split())

    assert "".join(name.split()) in compact
    assert all(page["outside"] == [] for page in pages)


# --------------------------------------------------------------------------
# Same validation as /reports
# --------------------------------------------------------------------------


@pytest.mark.parametrize("export", ["csv", "pdf"])
@pytest.mark.parametrize(
    "query",
    [
        {"start_date": "2026-12-31", "end_date": "2026-12-01"},
        {"end_date": "2026-12-31"},
        {**MONTH, "category": ""},
        {**MONTH, "format": "xlsx"},
    ],
)
def test_export_rejects_invalid_query(client, export, query):
    response = client.get(f"/reports/export/{export}", params=query)

    assert response.status_code == 422
    assert client.get("/reports", params=query).status_code == 422
