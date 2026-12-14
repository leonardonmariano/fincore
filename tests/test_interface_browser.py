"""Browser integration tests for the FinCore web interface.

The official API runs in a local uvicorn server, started once for this
module, and every test points it at a new temporary SQLite database.
Chromium is driven by Playwright (see requirements-dev.txt).

The browser clock is fixed at 2026-12-15 12:00 (America/Sao_Paulo), so
"this month" is December 2026 and the seeded data is deterministic.
"""

import json
import re
import socket
import threading
import time
import urllib.error
import urllib.request

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import pytest


sync_api = pytest.importorskip(
    "playwright.sync_api",
    reason="Playwright não instalado: use requirements-dev.txt",
)

import uvicorn  # noqa: E402

from playwright.sync_api import Page, expect  # noqa: E402

import app.main as main  # noqa: E402

from app.database import connection as connection_module  # noqa: E402
from app.database.schema import initialize_database  # noqa: E402
from conftest import CONNECTION_MODULES  # noqa: E402


FIXED_NOW = "2026-12-15T12:00:00-03:00"
TIMEZONE = "America/Sao_Paulo"
TODAY = "2026-12-15"
MONTH = {"start_date": "2026-12-01", "end_date": "2026-12-31"}
MAX_AMOUNT_CENTS = 2**63 - 1

VIEWPORTS = {
    "desktop": {"width": 1440, "height": 900},
    "tablet": {"width": 820, "height": 1180},
    "mobile": {"width": 390, "height": 844},
}

# Every endpoint the interface is expected to call.
OFFICIAL_ENDPOINTS = {
    ("GET", "/transactions"),
    ("POST", "/transactions"),
    ("GET", "/recurring"),
    ("POST", "/recurring"),
    ("POST", "/recurring/generate"),
    ("GET", "/accounts/payable"),
    ("GET", "/accounts/receivable"),
    ("GET", "/accounts/overdue"),
    ("GET", "/reports"),
    ("GET", "/reports/export/csv"),
    ("GET", "/reports/export/pdf"),
    ("GET", "/cash-flow"),
}

# Roles that are unusable without an accessible name.
NAMED_ROLES = {
    "button",
    "checkbox",
    "combobox",
    "dialog",
    "image",
    "img",
    "link",
    "listbox",
    "menuitem",
    "navigation",
    "radio",
    "searchbox",
    "slider",
    "spinbutton",
    "switch",
    "tab",
    "textbox",
}

SCREENS = {
    "dashboard": (
        "Dashboard financeiro",
        [
            "Saldo realizado",
            "R$ 3.200,00",
            "R$ 5.000,00",
            "A receber · R$ 900,00",
            "R$ 1.800,00",
            "A pagar · R$ 370,00",
            "R$ 3.730,00",
            "Agenda financeira",
            "Últimos movimentos",
            "Despesas por categoria",
        ],
    ),
    "income": ("Receitas", ["Salário", "Consultoria", "2 registros"]),
    "expense": (
        "Despesas",
        ["Aluguel", "Energia", "Internet", "Mercado", "4 registros"],
    ),
    "payable": ("Contas a pagar", ["Energia", "Internet", "2 registros"]),
    "receivable": ("Contas a receber", ["Consultoria", "1 registro"]),
    "overdue": ("Contas vencidas", ["Energia", "Vencido", "1 registro"]),
    "recurring": (
        "Transações recorrentes",
        ["Academia", "Saúde", "Ativa", "1 regra(s)"],
    ),
    "flow": (
        "Fluxo de caixa",
        [
            "R$ 3.200,00",
            "R$ 3.730,00",
            "Evolução do saldo",
            "Movimentos por mês",
            "dez/2026",
        ],
    ),
    "reports": (
        "Relatórios",
        [
            "Resumo por categoria",
            "Moradia",
            "Salário",
            "Serviços",
            "Total do período",
        ],
    ),
}

EXPECTED_REQUESTS = {
    "dashboard": {
        "/reports?start_date=2026-12-01&end_date=2026-12-31",
        "/cash-flow?start_date=2026-12-01&end_date=2026-12-31",
    },
    "payable": {f"/accounts/payable?reference_date={TODAY}"},
    "receivable": {f"/accounts/receivable?reference_date={TODAY}"},
    "overdue": {f"/accounts/overdue?reference_date={TODAY}"},
    "flow": {"/cash-flow?start_date=2026-12-01&end_date=2026-12-31"},
    "reports": {"/reports?start_date=2026-12-01&end_date=2026-12-31"},
}


# --------------------------------------------------------------------------
# Server, database and API helpers
# --------------------------------------------------------------------------


@dataclass
class DatabaseHolder:
    """Database the running server uses; each test replaces it."""

    path: Path


@pytest.fixture(scope="module")
def database_holder(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[DatabaseHolder]:
    holder = DatabaseHolder(tmp_path_factory.mktemp("ui") / "startup.db")

    def connect():
        return connection_module.get_connection(holder.path)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            main,
            "initialize_database",
            lambda: initialize_database(holder.path),
        )

        for module in CONNECTION_MODULES:
            patch.setattr(module, "get_connection", connect)

        yield holder


@pytest.fixture(scope="module")
def server(database_holder: DatabaseHolder) -> Iterator[str]:
    """Base URL of the official API running in a local thread."""

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]

    instance = uvicorn.Server(
        uvicorn.Config(
            main.app,
            log_level="warning",
            access_log=False,
            lifespan="on",
        )
    )
    thread = threading.Thread(
        target=instance.run,
        kwargs={"sockets": [sock]},
        daemon=True,
    )
    thread.start()

    deadline = time.monotonic() + 20

    while not instance.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            raise RuntimeError("The FinCore test server did not start.")

        time.sleep(0.05)

    yield f"http://127.0.0.1:{port}"

    instance.should_exit = True
    thread.join(timeout=20)
    sock.close()


@pytest.fixture
def database(database_holder: DatabaseHolder, tmp_path: Path) -> Path:
    """A new temporary database for one test."""

    path = tmp_path / "fincore_ui.db"
    initialize_database(path)
    database_holder.path = path
    return path


class Api:
    """Minimal JSON client for seeding and checking data."""

    def __init__(self, base: str):
        self.base = base
        # Local server: never route through a system proxy.
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({})
        )

    def __call__(self, method: str, path: str, body: object = None):
        request = urllib.request.Request(
            self.base + path,
            data=None if body is None else json.dumps(body).encode(),
            method=method,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
        )

        raw_bytes = method == "GET_BYTES"
        request.method = "GET" if raw_bytes else method

        with self.opener.open(request, timeout=10) as response:
            raw = response.read()

        if raw_bytes:
            return raw

        return json.loads(raw) if raw else None


@pytest.fixture
def api(server: str, database: Path) -> Api:
    return Api(server)


def add_transaction(
    api: Api,
    description: str,
    category: str,
    kind: str,
    amount_cents: int,
    due_date: str,
    settled: str | None = None,
    cancelled: bool = False,
) -> int:
    row = api(
        "POST",
        "/transactions",
        {
            "description": description,
            "category": category,
            "type": kind,
            "amount_cents": amount_cents,
            "due_date": due_date,
        },
    )

    if settled:
        api(
            "PATCH",
            f"/transactions/{row['id']}/settle",
            {"settlement_date": settled},
        )

    if cancelled:
        api("PATCH", f"/transactions/{row['id']}/cancel")

    return row["id"]


@pytest.fixture
def seeded(api: Api) -> dict[str, int]:
    """Movements of November and December 2026 plus one monthly rule."""

    ids = {
        "Bônus": add_transaction(
            api, "Bônus", "Salário", "income", 200000,
            "2026-11-20", settled="2026-11-20",
        ),
        "Salário": add_transaction(
            api, "Salário", "Salário", "income", 500000,
            "2026-12-05", settled="2026-12-05",
        ),
        "Aluguel": add_transaction(
            api, "Aluguel", "Moradia", "expense", 180000,
            "2026-12-10", settled="2026-12-10",
        ),
        "Energia": add_transaction(
            api, "Energia", "Moradia", "expense", 25000, "2026-12-08",
        ),
        "Internet": add_transaction(
            api, "Internet", "Serviços", "expense", 12000, "2026-12-20",
        ),
        "Consultoria": add_transaction(
            api, "Consultoria", "Serviços", "income", 90000, "2026-12-18",
        ),
        "Mercado": add_transaction(
            api, "Mercado", "Alimentação", "expense", 45000,
            "2026-12-12", cancelled=True,
        ),
    }
    ids["Academia"] = api(
        "POST",
        "/recurring",
        {
            "description": "Academia",
            "category": "Saúde",
            "type": "expense",
            "amount_cents": 9900,
            "due_day": 7,
            "start_date": "2026-10-01",
            "end_date": None,
        },
    )["id"]
    return ids


def find(api: Api, description: str) -> dict:
    matches = [
        row for row in api("GET", "/transactions")
        if row["description"] == description
    ]
    assert len(matches) == 1, matches
    return matches[0]


# --------------------------------------------------------------------------
# Browser helpers
# --------------------------------------------------------------------------


@dataclass
class Monitor:
    """Everything the page reports while a test runs."""

    base: str
    console_errors: list[str] = field(default_factory=list)
    page_errors: list[str] = field(default_factory=list)
    failed_requests: list[str] = field(default_factory=list)
    error_responses: list[str] = field(default_factory=list)
    api_calls: list[tuple[str, str]] = field(default_factory=list)

    def attach(self, page: Page) -> None:
        page.on(
            "console",
            lambda message: message.type == "error"
            and self.console_errors.append(message.text),
        )
        page.on("pageerror", lambda error: self.page_errors.append(str(error)))
        page.on(
            "requestfailed",
            lambda request: self.failed_requests.append(
                f"{request.method} {request.url} {request.failure}"
            ),
        )
        page.on(
            "response",
            lambda response: response.status >= 400
            and self.error_responses.append(
                f"{response.status} {response.request.method} {response.url}"
            ),
        )
        page.on(
            "request",
            lambda request: request.resource_type == "fetch"
            and self.api_calls.append(
                (request.method, request.url.removeprefix(self.base))
            ),
        )

    def assert_clean(self) -> None:
        assert self.console_errors == []
        assert self.page_errors == []
        assert self.failed_requests == []
        assert self.error_responses == []

    def assert_official_endpoints(self) -> None:
        unknown = set()

        for method, url in self.api_calls:
            path = urlsplit(url).path

            if (method, path) not in OFFICIAL_ENDPOINTS and not (
                _is_item_endpoint(method, path)
            ):
                unknown.add((method, path))

        assert unknown == set()


def _is_item_endpoint(method: str, path: str) -> bool:
    """Endpoints that address one record by id."""

    parts = path.strip("/").split("/")

    if len(parts) < 2 or not parts[1].isdigit():
        return False

    return (method, parts[0], tuple(parts[2:])) in {
        ("PUT", "transactions", ()),
        ("DELETE", "transactions", ()),
        ("PATCH", "transactions", ("settle",)),
        ("PATCH", "transactions", ("cancel",)),
        ("PUT", "recurring", ()),
        ("PATCH", "recurring", ("deactivate",)),
    }


OpenPage = Callable[..., tuple[Page, Monitor]]


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as playwright:
        instance = playwright.chromium.launch()
        yield instance
        instance.close()


@pytest.fixture
def open_page(browser, server: str, database: Path) -> Iterator[OpenPage]:
    contexts = []

    def open_(screen: str = "dashboard", viewport: str = "desktop"):
        context = browser.new_context(
            viewport=VIEWPORTS[viewport],
            locale="pt-BR",
            timezone_id=TIMEZONE,
            is_mobile=viewport != "desktop",
            has_touch=viewport != "desktop",
        )
        contexts.append(context)
        context.clock.set_fixed_time(FIXED_NOW)
        page = context.new_page()
        monitor = Monitor(server)
        monitor.attach(page)
        page.goto(f"{server}/app/#{screen}")
        wait_loaded(page)
        return page, monitor

    yield open_

    for context in contexts:
        context.close()


def wait_loaded(page: Page) -> None:
    page.wait_for_function(
        """() => document.querySelector('#content')
              ?.getAttribute('aria-busy') === 'false'
            && document.querySelector('#connection')
              ?.classList.contains('online')"""
    )


def wait_screen(page: Page, screen: str) -> None:
    """Wait until the screen reached by a hash navigation has loaded.

    The hashchange event that starts the load runs after the click
    returns, so until then aria-busy still describes the previous
    screen. load() sets the title and aria-busy="true" in the same
    task: once the title matches, wait_loaded waits for this load.
    """

    expect(page.locator("h1")).to_have_text(SCREENS[screen][0])
    wait_loaded(page)


def dom_problems(page: Page) -> list[str]:
    return page.evaluate(
        """() => {
            const problems = [];
            const root = document.documentElement;
            if (root.lang !== "pt-BR") problems.push(`lang=${root.lang}`);
            const count = (selector) => document.querySelectorAll(selector).length;
            if (count("main") !== 1) problems.push(`main: ${count("main")}`);
            if (count("h1") !== 1) problems.push(`h1: ${count("h1")}`);
            const ids = [...document.querySelectorAll("[id]")].map((el) => el.id);
            const repeated = ids.filter((id, i) => ids.indexOf(id) !== i);
            if (repeated.length) problems.push(`ids repetidos: ${repeated}`);
            for (const img of document.querySelectorAll("img:not([alt])"))
                problems.push(`img sem alt: ${img.outerHTML}`);
            for (const el of document.querySelectorAll(
                "[aria-labelledby],[aria-describedby],[aria-controls]"))
                for (const attr of ["aria-labelledby", "aria-describedby", "aria-controls"])
                    for (const id of (el.getAttribute(attr) || "").split(/\\s+/))
                        if (id && !document.getElementById(id))
                            problems.push(`${attr} aponta para #${id} inexistente`);
            // clientWidth, not innerWidth: mobile emulation widens the
            // window to fit overflowing content.
            if (root.scrollWidth > root.clientWidth + 1)
                problems.push(`rolagem horizontal: ${root.scrollWidth} > ${root.clientWidth}`);
            return problems;
        }"""
    )


def unnamed_controls(page: Page) -> list[str]:
    """Controls without an accessible name, as Chromium computes it."""

    session = page.context.new_cdp_session(page)

    try:
        problems = []

        for node in session.send("Accessibility.getFullAXTree")["nodes"]:
            if node.get("ignored"):
                continue

            role = node.get("role", {}).get("value", "")
            name = str(node.get("name", {}).get("value", "")).strip()

            if role not in NAMED_ROLES or name:
                continue

            element = "?"

            if "backendDOMNodeId" in node:
                described = session.send(
                    "DOM.describeNode",
                    {"backendNodeId": node["backendDOMNodeId"]},
                )["node"]
                element = (
                    f"<{described['localName']} "
                    f"{described.get('attributes', [])}>"
                )

            problems.append(f"{role} sem nome acessível: {element}")

        return problems
    finally:
        session.detach()


def kpi(page: Page, name: str):
    return page.locator(".kpi", has_text=name)


def row(page: Page, text: str):
    return page.locator("#content tbody tr", has_text=text)


def toast(page: Page):
    return page.locator("#toast")


def submit_dialog(page: Page) -> None:
    page.locator("#submit").click()


# --------------------------------------------------------------------------
# Screens in every viewport
# --------------------------------------------------------------------------


@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("screen", SCREENS)
def test_screen_renders_api_data_without_errors(
    open_page, seeded, screen, viewport
):
    page, monitor = open_page(screen, viewport)
    title, texts = SCREENS[screen]

    expect(page.locator("h1")).to_have_text(title)
    expect(page).to_have_title(f"{title} · FinCore")
    expect(page.locator(f'#nav a[href="#{screen}"]')).to_have_attribute(
        "aria-current", "page"
    )
    expect(page.locator("#connection")).to_have_text("API conectada")

    for text in texts:
        expect(page.locator("#content")).to_contain_text(text)

    if screen == "reports":
        expect(page.locator("#content")).not_to_contain_text("Alimentação")

    if screen == "income":
        expect(page.locator("#content")).not_to_contain_text("Bônus")

    if screen in ("dashboard", "flow"):
        expect(page.locator("canvas#plot")).to_have_attribute(
            "role", "slider"
        )

    assert dom_problems(page) == []
    assert unnamed_controls(page) == []
    monitor.assert_clean()
    monitor.assert_official_endpoints()

    paths = {url for method, url in monitor.api_calls if method == "GET"}

    assert {"/transactions", "/recurring"} <= paths
    assert EXPECTED_REQUESTS.get(screen, set()) <= paths


def test_empty_database_shows_empty_states(open_page, database):
    page, monitor = open_page("dashboard")
    content = page.locator("#content")

    expect(kpi(page, "Saldo realizado").locator("strong")).to_have_text(
        "R$ 0,00"
    )
    expect(content).to_contain_text("Sem movimentos no período")
    expect(content).to_contain_text(
        "A distribuição aparece após liquidar uma despesa."
    )
    expect(content).to_contain_text("Nenhum lançamento no período")
    expect(page.locator("canvas#plot")).to_have_attribute("role", "img")

    empty_texts = {
        "income": "Nenhum lançamento no período",
        "expense": "Nenhum lançamento no período",
        "payable": "Nenhum lançamento no período",
        "receivable": "Nenhum lançamento no período",
        "overdue": "Nenhum lançamento no período",
        "recurring": "Nenhuma recorrência neste período",
        "flow": "Nenhum movimento no fluxo",
        "reports": "Nenhuma categoria com movimento",
    }

    for screen, text in empty_texts.items():
        page.locator(f'#nav a[href="#{screen}"]').click()
        wait_screen(page, screen)
        expect(page.locator("h1")).to_have_text(SCREENS[screen][0])
        expect(content).to_contain_text(text)
        assert unnamed_controls(page) == []

    monitor.assert_clean()


# --------------------------------------------------------------------------
# Navigation
# --------------------------------------------------------------------------


def test_sidebar_navigation_reaches_every_screen(open_page, seeded):
    # Start on the last screen, so every click changes the screen.
    page, monitor = open_page("reports")

    for screen, (title, _) in SCREENS.items():
        page.locator(f'#nav a[href="#{screen}"]').click()
        wait_screen(page, screen)

        expect(page).to_have_url(f"{monitor.base}/app/#{screen}")
        expect(page.locator("h1")).to_have_text(title)
        expect(page.locator("#nav [aria-current=page]")).to_have_attribute(
            "href", f"#{screen}"
        )
        expect(page.locator("#main")).to_be_focused()

    page.go_back()
    wait_screen(page, "flow")
    expect(page.locator("h1")).to_have_text(SCREENS["flow"][0])
    monitor.assert_clean()


def test_skip_link_focuses_content_without_leaving_screen(open_page, seeded):
    page, monitor = open_page("income")

    page.keyboard.press("Tab")
    expect(page.locator(".skip")).to_be_focused()
    page.keyboard.press("Enter")

    expect(page.locator("#main")).to_be_focused()
    expect(page).to_have_url(f"{monitor.base}/app/#income")
    expect(page.locator("h1")).to_have_text("Receitas")
    monitor.assert_clean()


def test_mobile_menu_opens_traps_focus_and_closes(open_page, seeded):
    page, monitor = open_page("dashboard", "mobile")
    menu = page.locator("#menu")
    body = page.locator("body")
    links = page.locator("#sidebar a")

    expect(menu).to_be_visible()
    expect(page.locator("#sidebar")).to_have_attribute("inert", "")

    menu.click()
    expect(body).to_have_class("navopen")
    expect(menu).to_have_attribute("aria-expanded", "true")
    expect(page.locator('#nav a[aria-current="page"]')).to_be_focused()

    links.last.focus()
    page.keyboard.press("Tab")
    expect(links.first).to_be_focused()
    page.keyboard.press("Shift+Tab")
    expect(links.last).to_be_focused()

    page.keyboard.press("Escape")
    expect(body).not_to_have_class("navopen")
    expect(menu).to_have_attribute("aria-expanded", "false")
    expect(menu).to_be_focused()

    menu.click()
    page.locator("#scrim").click()
    expect(body).not_to_have_class("navopen")

    menu.click()
    page.locator('#nav a[href="#income"]').click()
    wait_screen(page, "income")
    expect(page.locator("h1")).to_have_text("Receitas")
    expect(body).not_to_have_class("navopen")
    assert dom_problems(page) == []
    monitor.assert_clean()


# --------------------------------------------------------------------------
# Transactions: create, edit, settle, cancel, delete
# --------------------------------------------------------------------------


def test_create_edit_and_settle_income(open_page, api, seeded):
    page, monitor = open_page("income")

    page.get_by_role("button", name="Novo lançamento").click()
    dialog = page.locator("#dialog")
    expect(dialog).to_be_visible()
    expect(page.locator("#dialogTitle")).to_have_text("Novo lançamento")
    expect(page.locator('#editor [name="type"]')).to_have_value("income")
    expect(page.locator('#editor [name="due_date"]')).to_have_value(TODAY)

    page.locator('#editor [name="description"]').fill("Freelance")
    page.locator('#editor [name="category"]').fill("Projetos")
    page.locator('#editor [name="amount"]').fill("1.234,56")
    submit_dialog(page)

    expect(toast(page)).to_have_text("Lançamento salvo.")
    expect(dialog).to_be_hidden()
    wait_loaded(page)
    expect(row(page, "Freelance")).to_contain_text("+R$ 1.234,56")
    created = find(api, "Freelance")
    assert created["amount_cents"] == 123456
    assert created["type"] == "income"
    assert created["due_date"] == TODAY

    row(page, "Freelance").get_by_role("button", name="Editar").click()
    expect(page.locator("#dialogTitle")).to_have_text("Editar lançamento")
    amount = page.locator('#editor [name="amount"]')
    expect(amount).to_have_value("1.234,56")
    amount.fill("2.000,00")
    submit_dialog(page)

    expect(toast(page)).to_have_text("Lançamento salvo.")
    wait_loaded(page)
    expect(row(page, "Freelance")).to_contain_text("+R$ 2.000,00")
    assert find(api, "Freelance")["amount_cents"] == 200000

    row(page, "Freelance").get_by_role("button", name="Liquidar").click()
    expect(page.locator("#dialogTitle")).to_have_text("Liquidar lançamento")
    expect(page.locator('#editor [name="settlement_date"]')).to_have_value(
        TODAY
    )
    submit_dialog(page)

    expect(toast(page)).to_have_text("Liquidação registrada.")
    wait_loaded(page)
    expect(row(page, "Freelance")).to_contain_text("Liquidado")
    expect(row(page, "Freelance")).to_contain_text("15/12/2026")
    settled = find(api, "Freelance")
    assert settled["status"] == "settled"
    assert settled["settlement_date"] == TODAY

    monitor.assert_clean()
    monitor.assert_official_endpoints()


def test_cancel_and_delete_ask_for_confirmation(open_page, api, seeded):
    page, monitor = open_page("expense")
    dialog = page.locator("#dialog")

    row(page, "Internet").get_by_role("button", name="Cancelar").click()
    expect(page.locator("#dialogTitle")).to_have_text("Cancelar lançamento")
    expect(dialog).to_contain_text(
        "Cancelar este lançamento? Ele será retirado das projeções."
    )
    expect(page.locator("#editor footer [data-close]")).to_be_focused()
    page.locator("#editor footer [data-close]").click()
    expect(dialog).to_be_hidden()
    assert find(api, "Internet")["status"] == "pending"

    row(page, "Internet").get_by_role("button", name="Cancelar").click()
    page.get_by_role("button", name="Confirmar").click()
    expect(toast(page)).to_have_text("Alteração confirmada.")
    wait_loaded(page)
    expect(row(page, "Internet")).to_contain_text("Cancelado")
    assert find(api, "Internet")["status"] == "cancelled"

    row(page, "Energia").get_by_role("button", name="Excluir").click()
    expect(page.locator("#dialogTitle")).to_have_text("Excluir lançamento")
    expect(dialog).to_contain_text("A exclusão é definitiva.")
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    assert find(api, "Energia")["status"] == "pending"

    row(page, "Energia").get_by_role("button", name="Excluir").click()
    page.get_by_role("button", name="Confirmar").click()
    expect(toast(page)).to_have_text("Alteração confirmada.")
    wait_loaded(page)
    expect(row(page, "Energia")).to_have_count(0)
    expect(page.locator("#content")).to_contain_text("3 registros")

    with pytest.raises(urllib.error.HTTPError) as error:
        api("GET", f"/transactions/{seeded['Energia']}")

    assert error.value.code == 404

    mutations = [call for call in monitor.api_calls if call[0] != "GET"]

    assert mutations == [
        ("PATCH", f"/transactions/{seeded['Internet']}/cancel"),
        ("DELETE", f"/transactions/{seeded['Energia']}"),
    ]
    monitor.assert_clean()


def test_form_validation_blocks_invalid_input(open_page, seeded):
    page, monitor = open_page("income")
    error = page.locator("#formError")

    page.get_by_role("button", name="Novo lançamento").click()
    submit_dialog(page)
    expect(error).to_have_text("Preencha o campo Descrição.")
    description = page.locator('#editor [name="description"]')
    expect(description).to_have_attribute("aria-invalid", "true")
    expect(description).to_be_focused()

    description.fill("Teste")
    page.locator('#editor [name="category"]').fill("Testes")
    amount = page.locator('#editor [name="amount"]')

    for value, message in [
        ("abc", "Informe um valor em reais, como 1.234,56."),
        ("0,00", "Valor fora do intervalo permitido."),
        ("92.233.720.368.547.758,08", "Valor fora do intervalo permitido."),
    ]:
        amount.fill(value)
        submit_dialog(page)
        expect(error).to_have_text(message)
        expect(amount).to_have_attribute("aria-invalid", "true")

    assert [call for call in monitor.api_calls if call[0] != "GET"] == []
    monitor.assert_clean()


def test_server_rejection_is_shown_in_form(open_page, api, seeded):
    page, monitor = open_page("expense")

    row(page, "Internet").get_by_role("button", name="Editar").click()
    api(
        "PATCH",
        f"/transactions/{seeded['Internet']}/settle",
        {"settlement_date": TODAY},
    )
    page.locator('#editor [name="amount"]').fill("150,00")
    submit_dialog(page)

    expect(page.locator("#formError")).to_have_text(
        "Only pending transactions can be updated."
    )
    expect(page.locator("#dialog")).to_be_visible()
    expect(page.locator("#submit")).to_be_enabled()
    assert find(api, "Internet")["amount_cents"] == 12000

    assert monitor.error_responses == [
        f"409 PUT {monitor.base}/transactions/{seeded['Internet']}"
    ]
    assert len(monitor.console_errors) == 1
    assert "409" in monitor.console_errors[0]
    assert monitor.page_errors == []
    assert monitor.failed_requests == []


# --------------------------------------------------------------------------
# Recurring transactions
# --------------------------------------------------------------------------


def test_recurrence_create_generate_edit_and_deactivate(
    open_page, api, seeded
):
    page, monitor = open_page("recurring")

    page.get_by_role("button", name="Nova recorrência").click()
    expect(page.locator("#dialogTitle")).to_have_text("Nova recorrência")
    expect(page.locator('#editor [name="type"]')).to_have_value("expense")
    page.locator('#editor [name="description"]').fill("Streaming")
    page.locator('#editor [name="category"]').fill("Lazer")
    page.locator('#editor [name="amount"]').fill("39,90")
    page.locator('#editor [name="due_day"]').fill("10")
    page.locator('#editor [name="start_date"]').fill("2026-12-01")
    submit_dialog(page)

    expect(toast(page)).to_have_text("Recorrência salva.")
    wait_loaded(page)
    expect(page.locator("#content")).to_contain_text("2 regra(s)")
    expect(row(page, "Streaming")).to_contain_text("R$ 39,90")

    for message in [
        "2 parcela(s) gerada(s) · 0 já existente(s).",
        "0 parcela(s) gerada(s) · 2 já existente(s).",
    ]:
        page.get_by_role("button", name="Gerar parcelas").click()
        expect(page.locator("#dialogTitle")).to_have_text("Gerar ocorrências")
        expect(page.locator('#editor [name="start_date"]')).to_have_value(
            "2026-12-01"
        )
        expect(page.locator('#editor [name="end_date"]')).to_have_value(
            "2026-12-31"
        )
        submit_dialog(page)
        expect(toast(page)).to_have_text(message)
        wait_loaded(page)

    academia = find(api, "Academia")
    streaming = find(api, "Streaming")
    assert (academia["due_date"], academia["amount_cents"]) == (
        "2026-12-07",
        9900,
    )
    assert (streaming["due_date"], streaming["amount_cents"]) == (
        "2026-12-10",
        3990,
    )

    row(page, "Academia").get_by_role("button", name="Editar regra").click()
    expect(page.locator("#dialogTitle")).to_have_text("Editar recorrência")
    page.locator('#editor [name="amount"]').fill("119,90")
    submit_dialog(page)
    expect(toast(page)).to_have_text("Recorrência salva.")
    wait_loaded(page)
    expect(row(page, "Academia")).to_contain_text("R$ 119,90")
    assert api("GET", f"/recurring/{seeded['Academia']}")["amount_cents"] == (
        11990
    )
    assert find(api, "Academia")["amount_cents"] == 9900

    row(page, "Streaming").get_by_role("button", name="Desativar").click()
    expect(page.locator("#dialog")).to_contain_text(
        "Desativar esta regra? As parcelas já geradas serão preservadas."
    )
    page.get_by_role("button", name="Confirmar").click()
    expect(toast(page)).to_have_text("Alteração confirmada.")
    wait_loaded(page)
    expect(row(page, "Streaming")).to_contain_text("Inativa")
    expect(
        row(page, "Streaming").get_by_role("button", name="Desativar")
    ).to_have_count(0)
    assert find(api, "Streaming")["status"] == "pending"

    page.locator('#nav a[href="#expense"]').click()
    wait_screen(page, "expense")

    for description in ("Academia", "Streaming"):
        parcel = row(page, description)
        expect(parcel.get_by_role("button", name="Cancelar")).to_have_count(1)
        expect(parcel.get_by_role("button", name="Excluir")).to_have_count(0)

    monitor.assert_clean()
    monitor.assert_official_endpoints()


# --------------------------------------------------------------------------
# Filters, cash flow and precision
# --------------------------------------------------------------------------


def test_category_and_period_filters_query_the_api(open_page, seeded):
    page, monitor = open_page("dashboard")

    page.locator("#category").select_option("Moradia")
    wait_loaded(page)
    expect(kpi(page, "Receitas recebidas").locator("strong")).to_have_text(
        "R$ 0,00"
    )
    expect(kpi(page, "Despesas pagas").locator("strong")).to_have_text(
        "R$ 1.800,00"
    )
    expect(kpi(page, "Despesas pagas")).to_contain_text("A pagar · R$ 250,00")
    expect(kpi(page, "Saldo realizado").locator("strong")).to_have_text(
        "−R$ 1.800,00"
    )
    expect(kpi(page, "Saldo projetado").locator("strong")).to_have_text(
        "−R$ 2.050,00"
    )
    paths = {url for _, url in monitor.api_calls}
    assert (
        "/reports?start_date=2026-12-01&end_date=2026-12-31&category=Moradia"
        in paths
    )
    assert (
        "/cash-flow?start_date=2026-12-01&end_date=2026-12-31"
        "&category=Moradia" in paths
    )

    page.locator("#category").select_option("")
    wait_loaded(page)
    page.locator("#preset").select_option("quarter")
    wait_loaded(page)
    expect(kpi(page, "Receitas recebidas").locator("strong")).to_have_text(
        "R$ 7.000,00"
    )
    expect(kpi(page, "Saldo realizado").locator("strong")).to_have_text(
        "R$ 5.200,00"
    )
    expect(kpi(page, "Saldo projetado").locator("strong")).to_have_text(
        "R$ 5.730,00"
    )

    page.locator('#nav a[href="#flow"]').click()
    wait_screen(page, "flow")
    november = row(page, "nov/2026").locator("td")
    december = row(page, "dez/2026").locator("td")
    expect(november).to_have_text(
        [
            "nov/2026", "R$ 2.000,00", "R$ 0,00", "R$ 0,00", "R$ 0,00",
            "R$ 2.000,00", "R$ 2.000,00",
        ]
    )
    expect(december).to_have_text(
        [
            "dez/2026", "R$ 5.000,00", "R$ 1.800,00", "R$ 900,00",
            "R$ 370,00", "R$ 5.200,00", "R$ 5.730,00",
        ]
    )
    expect(row(page, "out/2026")).to_have_count(0)

    page.locator("#preset").select_option("custom")
    expect(page.locator("#from")).to_be_visible()
    page.locator("#from").fill("2026-12-20")
    page.locator("#to").fill("2026-12-01")
    calls = len(monitor.api_calls)
    page.get_by_role("button", name="Aplicar").click()
    expect(toast(page)).to_have_text("A data final antecede a inicial.")
    expect(toast(page)).to_have_class("show error")
    assert len(monitor.api_calls) == calls

    page.locator("#from").fill("2026-12-01")
    page.locator("#to").fill("2026-12-09")
    page.get_by_role("button", name="Aplicar").click()
    wait_loaded(page)
    expect(kpi(page, "Receitas recebidas").locator("strong")).to_have_text(
        "R$ 5.000,00"
    )
    expect(kpi(page, "Despesas pagas").locator("strong")).to_have_text(
        "R$ 0,00"
    )
    expect(kpi(page, "Despesas pagas")).to_contain_text("A pagar · R$ 250,00")
    expect(kpi(page, "Saldo projetado").locator("strong")).to_have_text(
        "R$ 4.750,00"
    )

    page.locator("#preset").select_option("all")
    wait_loaded(page)
    expect(kpi(page, "Saldo realizado").locator("strong")).to_have_text(
        "R$ 5.200,00"
    )
    expect(row(page, "nov/2026")).to_have_count(1)
    expect(row(page, "dez/2026").locator("td").last).to_have_text(
        "R$ 5.730,00"
    )
    assert (
        "GET",
        "/cash-flow?start_date=2026-11-20&end_date=2026-11-30",
    ) in monitor.api_calls

    monitor.assert_clean()
    monitor.assert_official_endpoints()


def test_amounts_beyond_javascript_safe_integers_stay_exact(open_page, api):
    for day in ("2026-12-05", "2026-12-06"):
        add_transaction(
            api, f"Aporte {day}", "Investimentos", "income",
            MAX_AMOUNT_CENTS, day, settled=day,
        )

    page, monitor = open_page("dashboard")
    double = "R$ 184.467.440.737.095.516,14"
    single = "R$ 92.233.720.368.547.758,07"

    expect(kpi(page, "Receitas recebidas").locator("strong")).to_have_text(
        double
    )
    expect(kpi(page, "Saldo realizado").locator("strong")).to_have_text(double)

    page.locator('#nav a[href="#expense"]').click()
    wait_screen(page, "expense")
    page.get_by_role("button", name="Novo lançamento").click()
    page.locator('#editor [name="description"]').fill("Limite")
    page.locator('#editor [name="category"]').fill("Teste")
    page.locator('#editor [name="amount"]').fill("92.233.720.368.547.758,07")
    submit_dialog(page)
    expect(toast(page)).to_have_text("Lançamento salvo.")
    wait_loaded(page)
    expect(row(page, "Limite")).to_contain_text(f"−{single}")
    assert find(api, "Limite")["amount_cents"] == MAX_AMOUNT_CENTS

    page.locator('#nav a[href="#reports"]').click()
    wait_screen(page, "reports")
    expect(kpi(page, "Despesas pagas")).to_contain_text(f"A pagar · {single}")
    expect(kpi(page, "Saldo projetado").locator("strong")).to_have_text(single)
    expect(row(page, "Total do período").locator("td")).to_have_text(
        ["Total do período", double, "R$ 0,00", double, "R$ 0,00",
         single, single]
    )
    monitor.assert_clean()


# --------------------------------------------------------------------------
# Loading and failure states
# --------------------------------------------------------------------------


def test_loading_state_is_announced_until_data_arrives(
    browser, server, seeded
):
    context = browser.new_context(
        viewport=VIEWPORTS["desktop"], locale="pt-BR", timezone_id=TIMEZONE
    )
    context.clock.set_fixed_time(FIXED_NOW)
    held = []

    def hold(route):
        held.append(route)

    try:
        page = context.new_page()
        monitor = Monitor(server)
        monitor.attach(page)
        page.route(f"{server}/transactions", hold)
        page.goto(f"{server}/app/#income")

        expect(page.locator("#content .loading")).to_have_text(
            "Carregando dados financeiros…"
        )
        expect(page.locator("#content")).to_have_attribute("aria-busy", "true")
        expect(page.locator("#connection")).to_contain_text("Conectando")
        assert len(held) == 1

        held[0].continue_()
        page.unroute(f"{server}/transactions")
        wait_loaded(page)
        expect(page.locator("#content")).to_contain_text("Salário")
        monitor.assert_clean()
    finally:
        context.close()


def test_database_failure_shows_error_and_retry(
    open_page, database_holder, database, tmp_path, seeded
):
    page, monitor = open_page("dashboard")
    database_holder.path = tmp_path / "ausente" / "fincore.db"

    page.locator('#nav a[href="#reports"]').click()
    content = page.locator("#content")
    expect(content).to_contain_text("Falha ao carregar")
    expect(content).to_contain_text("An unexpected database error occurred.")
    expect(page.locator("#connection")).to_have_text("Falha na consulta")
    expect(content).to_have_attribute("aria-busy", "false")
    retry = page.get_by_role("button", name="Tentar novamente")
    expect(retry).to_be_visible()

    assert monitor.error_responses
    assert all(
        entry.startswith("500 GET ") for entry in monitor.error_responses
    )
    assert monitor.console_errors
    assert all(
        "status of 500" in message for message in monitor.console_errors
    )
    assert monitor.page_errors == []

    database_holder.path = database
    errors = len(monitor.error_responses)
    retry.click()
    wait_loaded(page)
    expect(page.locator("h1")).to_have_text("Relatórios")
    expect(content).to_contain_text("Total do período")
    expect(page.locator("#connection")).to_have_text("API conectada")
    assert len(monitor.error_responses) == errors


# --------------------------------------------------------------------------
# Report exports
# --------------------------------------------------------------------------


def test_report_exports_download_the_api_files(open_page, api, seeded):
    page, monitor = open_page("reports")
    page.locator("#category").select_option("Moradia")
    wait_loaded(page)
    query = "start_date=2026-12-01&end_date=2026-12-31&category=Moradia"

    downloads = []
    page.on("download", lambda download: downloads.append(download))

    for format_ in ("csv", "pdf"):
        page.get_by_role("button", name=f"Exportar {format_.upper()}").click()

        # Fails fast, showing the interface message, while the export
        # endpoint is not implemented.
        expect(toast(page)).to_have_text(
            f"Relatório {format_.upper()} exportado."
        )
        assert len(downloads) == 1
        download = downloads.pop()
        content = Path(download.path()).read_bytes()

        assert download.suggested_filename == (
            f"fincore-relatorio_2026-12-01_2026-12-31.{format_}"
        )
        assert ("GET", f"/reports/export/{format_}?{query}") in (
            monitor.api_calls
        )

        if format_ == "csv":
            assert content == api(
                "GET_BYTES", f"/reports/export/csv?{query}"
            )

    assert content.startswith(b"%PDF-")
    monitor.assert_clean()
    monitor.assert_official_endpoints()


def test_report_export_shows_progress_and_restores_button(
    open_page, server, seeded
):
    page, monitor = open_page("reports")
    held = []

    def hold(route):
        held.append(route)

    export_url = re.compile(re.escape(f"{server}/reports/export/csv?"))
    page.route(export_url, hold)
    export = page.get_by_role("button", name="Exportar CSV")
    export.click()

    busy = page.locator('[data-action="csv"]')
    expect(busy).to_have_text("Exportando…")
    expect(busy).to_be_disabled()
    expect(busy).to_have_attribute("aria-busy", "true")
    assert len(held) == 1

    held[0].continue_()
    page.unroute(export_url)

    expect(toast(page)).to_have_class(re.compile(r"\bshow\b"))
    expect(busy).to_have_text("Exportar CSV")
    expect(busy).to_be_enabled()
    expect(busy).not_to_have_attribute("aria-busy", "true")


def test_report_export_failure_is_reported(
    open_page, database_holder, database, tmp_path, seeded
):
    page, monitor = open_page("reports")
    database_holder.path = tmp_path / "ausente" / "fincore.db"

    page.get_by_role("button", name="Exportar PDF").click()

    expect(toast(page)).to_have_text(
        "Falha na exportação: An unexpected database error occurred."
    )
    expect(toast(page)).to_have_class("show error")
    expect(page.get_by_role("button", name="Exportar PDF")).to_be_enabled()
    assert monitor.error_responses == [
        "500 GET "
        f"{monitor.base}/reports/export/pdf"
        "?start_date=2026-12-01&end_date=2026-12-31"
    ]
    assert monitor.page_errors == []
