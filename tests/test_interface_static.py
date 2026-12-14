"""The official API serves the web interface at /app/.

These checks need no browser: they confirm the static files are served
as they are on disk, with the right media types, and that the API and
Swagger keep working beside them.
"""

from pathlib import Path

import pytest


FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

ASSETS = {
    "index.html": "text/html",
    "style.css": "text/css",
    "app.js": "text/javascript",
    "ui.js": "text/javascript",
    "views.js": "text/javascript",
    "forms.js": "text/javascript",
    "fincore.svg": "image/svg+xml",
}


@pytest.fixture
def client(api_client):
    return api_client


def test_app_without_trailing_slash_redirects_to_interface(client):
    response = client.get("/app", follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"].endswith("/app/")


def test_app_serves_index_page(client):
    response = client.get("/app/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.content == (FRONTEND / "index.html").read_bytes()
    assert '<html lang="pt-BR">' in response.text
    assert '<script type="module" src="./app.js">' in response.text


@pytest.mark.parametrize(("name", "media_type"), ASSETS.items())
def test_app_serves_every_asset_with_its_media_type(client, name, media_type):
    response = client.get(f"/app/{name}")

    assert response.status_code == 200
    assert response.headers["content-type"].split(";")[0] == media_type
    assert response.content == (FRONTEND / name).read_bytes()


def test_frontend_directory_holds_only_known_assets():
    assert sorted(path.name for path in FRONTEND.iterdir()) == sorted(ASSETS)


@pytest.mark.parametrize(
    "path",
    [
        "/app/missing.js",
        "/app/%2e%2e/app/main.py",
        "/app/..%2fapp%2fmain.py",
    ],
)
def test_app_does_not_serve_files_outside_frontend(client, path):
    response = client.get(path)

    assert response.status_code == 404


def test_swagger_and_openapi_remain_available(client):
    docs = client.get("/docs")
    schema = client.get("/openapi.json")

    assert docs.status_code == 200
    assert "swagger" in docs.text.lower()
    assert schema.status_code == 200

    paths = schema.json()["paths"]

    assert not any(path.startswith("/app") for path in paths)
    assert {
        "/transactions",
        "/accounts/payable",
        "/recurring/generate",
        "/cash-flow",
        "/reports",
    } <= set(paths)


def test_api_routes_still_answer_beside_interface(client):
    response = client.get("/transactions")

    assert response.status_code == 200
    assert response.json() == []
