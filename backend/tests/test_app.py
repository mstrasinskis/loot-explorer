import json
import logging
from collections.abc import Callable, Iterator

import httpx
import httpx2
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import REPOSITORY_URL, Settings, app_version
from app.main import create_app, is_trusted_host
from tests.conftest import bearer, create_account
from tests.helpers import CLIENT_HEADERS, LOCAL_URL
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
        "backgroundBlur": True,
        "backgroundBlurStops": 0,
        "lastBackgroundBlurStop": None,
    }


def test_health_says_that_an_instance_with_the_setting_off_blurs_no_background(
    make_settings: Callable[..., Settings],
) -> None:
    app = create_app(make_settings(background_blur_model="off"))

    with TestClient(app, base_url=LOCAL_URL) as client:
        response = client.get("/api/health")

    assert response.json()["backgroundBlur"] is False


def test_health_gives_the_source_that_the_settings_name(
    make_settings: Callable[..., Settings],
) -> None:
    app = create_app(make_settings(source_url="https://example.com/loot-explorer-fork"))

    with TestClient(app, base_url=LOCAL_URL) as client:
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


@pytest.fixture
def instance(make_settings: Callable[..., Settings]) -> Iterator[TestClient]:
    """An instance that people open at https://loot.example.com."""
    app = create_app(make_settings(base_url="https://loot.example.com"))
    with TestClient(app, base_url=LOCAL_URL) as client:
        yield client


@pytest.mark.parametrize(
    "host",
    [
        "loot.example.com",
        "LOOT.Example.com:443",
        "localhost",
        "localhost:8000",
        "app.localhost:5173",
        "127.0.0.1:8000",
        "[::1]:8000",
        "192.168.1.20:8000",
    ],
)
def test_the_api_answers_the_host_of_base_url_and_the_machines_own(
    instance: TestClient, host: str
) -> None:
    response = instance.get("/api/nothing", headers={"Host": host})

    assert response.status_code == 404


@pytest.mark.parametrize(
    "host",
    [
        "attacker.example",
        "attacker.example:8000",
        "loot.example.com.attacker.example",
        "localhost.attacker.example",
        "127.0.0.1.nip.io",
        "loot.example.com.",
        "user@localhost",
        "[::1",
    ],
)
def test_the_api_refuses_any_other_host_such_as_a_rebound_pages(
    instance: TestClient, caplog: pytest.LogCaptureFixture, host: str
) -> None:
    with caplog.at_level(logging.INFO, logger="app"):
        # The client header and a JSON body, as a rebound page's script would send them
        response = instance.post(
            "/api/accounts/options",
            json={"name": "Ana Lee"},
            headers={"Host": host, **CLIENT_HEADERS},
        )

    assert response.status_code == 400
    assert response.json()["error"] == {
        "code": "invalid_request",
        "message": "The Host header names no address of this instance.",
        "details": None,
    }
    [line] = request_lines(caplog)
    assert (line["path"], line["status"], line["error_code"]) == (
        "/api/accounts/options",
        400,
        "invalid_request",
    )


def test_a_request_without_a_host_is_refused() -> None:
    assert not is_trusted_host("", "loot.example.com")
    assert is_trusted_host("loot.example.com", "loot.example.com")


def test_the_health_check_answers_any_host(instance: TestClient) -> None:
    # A host's checks send names of their own, such as healthcheck.railway.app.
    response = instance.get("/api/health", headers={"Host": "healthcheck.railway.app"})

    assert response.status_code == 200


@pytest.mark.parametrize("path", ["/api/health", "/api/nothing"])
def test_the_apis_responses_are_kept_by_no_cache(client: TestClient, path: str) -> None:
    assert client.get(path).headers["Cache-Control"] == "no-store"


def test_a_page_outside_the_api_names_no_caching_of_the_apis(client: TestClient) -> None:
    assert "cache-control" not in client.get("/openapi.json").headers
