import json
import logging
from collections.abc import Callable

import httpx
import httpx2
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import REPOSITORY_URL, Settings, app_version
from app.main import create_app
from tests.conftest import bearer, create_account
from tests.photos import create_item, jpeg, put_photo

GZIP_ONLY = {"Accept-Encoding": "gzip"}


def preflight(client: TestClient, origin: str, method: str = "POST") -> httpx2.Response:
    return client.options(
        "/api/health",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization, content-type, x-requested-with",
        },
    )


def test_health_returns_ok_with_the_version_and_the_source_without_outbound_calls(
    client: TestClient,
) -> None:
    # respx rejects any outbound httpx request that the test did not mock.
    with respx.mock:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": app_version(),
        "sourceUrl": f"{REPOSITORY_URL}/tree/v{app_version()}",
    }


def test_health_gives_the_source_that_the_settings_name(
    make_settings: Callable[..., Settings],
) -> None:
    app = create_app(make_settings(source_url="https://example.com/loot-explorer-fork"))

    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.json()["sourceUrl"] == "https://example.com/loot-explorer-fork"


def request_lines(caplog: pytest.LogCaptureFixture) -> list[dict[str, object]]:
    return [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main"
    ]


def test_a_health_check_that_answered_200_writes_no_line(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app"):
        health = client.get("/api/health")
        other = client.get("/openapi.json")

    assert health.status_code == other.status_code == 200
    # It still has its ID.
    assert health.headers["X-Request-ID"]
    assert [(line["path"], line["status"]) for line in request_lines(caplog)] == [
        ("/openapi.json", 200)
    ]


def test_a_health_check_that_failed_keeps_its_line(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app"):
        response = client.post("/api/health")

    assert response.status_code == 405
    [line] = request_lines(caplog)
    assert (line["method"], line["path"], line["status"]) == ("POST", "/api/health", 405)


def test_the_apis_version_is_the_apps(client: TestClient) -> None:
    assert client.get("/openapi.json").json()["info"]["version"] == app_version()


def test_the_api_allows_no_other_origin(client: TestClient) -> None:
    # The frontend comes from the API's origin, so no CORS header lets another one in (ADR-0033).
    response = preflight(client, "http://localhost:5173")
    request = client.get("/api/health", headers={"Origin": "http://localhost:5173"})

    assert "access-control-allow-origin" not in response.headers
    assert "access-control-allow-origin" not in request.headers
    assert request.status_code == 200


def test_a_json_answer_goes_compressed_to_a_client_that_accepts_gzip(client: TestClient) -> None:
    compressed = client.get("/openapi.json", headers=GZIP_ONLY)
    plain = client.get("/openapi.json", headers={"Accept-Encoding": "identity"})

    assert compressed.headers["Content-Encoding"] == "gzip"
    assert "Accept-Encoding" in compressed.headers["Vary"]
    assert int(compressed.headers["Content-Length"]) < len(plain.content) / 4
    assert compressed.json() == plain.json()
    assert "Content-Encoding" not in plain.headers


@pytest.mark.anyio
async def test_the_catalog_goes_compressed_and_its_pictures_and_its_export_as_they_are(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    for _ in range(5):
        await create_item(api, token)
    await put_photo(api, token, item_id, jpeg(1000, 500))
    headers = bearer(token) | GZIP_ONLY

    catalog = await api.get("/api/items", headers=headers)

    assert catalog.headers["Content-Encoding"] == "gzip"
    assert len(catalog.json()["items"]) == 6
    for path in (
        f"/api/items/{item_id}/thumbnail",
        f"/api/items/{item_id}/photo",
        "/api/catalog/export",
    ):
        response = await api.get(path, headers=headers)
        assert response.status_code == 200, path
        # Large enough that a JSON answer of its size would go compressed
        assert len(response.content) >= 500, path
        assert "Content-Encoding" not in response.headers, path
