"""The built frontend that the backend serves from STATIC_DIR, on the app's one origin, with the
site's security headers on every response (app/frontend.py, ADR-0033)."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import starlette.responses
from fastapi.testclient import TestClient

from app.config import Settings
from app.frontend import CONTENT_SECURITY_POLICY, HASHED_ASSETS_CACHE, UNHASHED_CACHE
from app.main import create_app
from tests.conftest import without_accounts
from tests.helpers import LOCAL_URL

INDEX = "<!doctype html><title>Loot Explorer</title>"
SCRIPT = "console.log('app')"
SCRIPT_PATH = "/assets/index-Bx1c2d3e.js"


@pytest.fixture
def build(tmp_path: Path) -> Path:
    """A build as Vite writes it, index.html, the hashed files of assets/ and a file of public/,
    with a file beside it that no request may read."""
    directory = tmp_path / "static"
    (directory / "assets").mkdir(parents=True)
    (directory / "index.html").write_text(INDEX)
    (directory / SCRIPT_PATH.lstrip("/")).write_text(SCRIPT)
    (directory / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("not for the site")
    return directory


@pytest.fixture
def site(make_settings: Callable[..., Settings], build: Path) -> Iterator[TestClient]:
    app = without_accounts(create_app(make_settings(static_dir=build)))
    with TestClient(app, base_url=LOCAL_URL) as client:
        yield client


def test_the_files_of_the_build_are_served(site: TestClient) -> None:
    page = site.get("/")
    script = site.get(SCRIPT_PATH)
    icon = site.get("/favicon.svg")

    assert (page.status_code, page.text) == (200, INDEX)
    assert page.headers["content-type"].startswith("text/html")
    assert (script.status_code, script.text) == (200, SCRIPT)
    assert icon.status_code == 200


@pytest.mark.parametrize(
    ("path", "content_type"),
    [
        ("/", "text/html; charset=utf-8"),
        ("/things", "text/html; charset=utf-8"),
        (SCRIPT_PATH, "text/javascript; charset=utf-8"),
        ("/assets/index-Cx2d3e4f.css", "text/css; charset=utf-8"),
        ("/favicon.svg", "image/svg+xml"),
        ("/manifest.webmanifest", "application/manifest+json"),
        ("/assets/onest-latin-wght-normal-Dx3e4f5a.woff2", "font/woff2"),
        ("/assets/onest-latin-400-normal-Ex4f5a6b.woff", "font/woff"),
    ],
)
def test_each_kind_of_file_of_the_build_gets_its_type_whatever_the_hosts_table(
    site: TestClient,
    build: Path,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    content_type: str,
) -> None:
    # A host that knows no type at all; python:3.13-slim knows only Python's own, without fonts.
    monkeypatch.setattr(starlette.responses, "guess_type", lambda *args, **kwargs: (None, None))
    file = build / path.lstrip("/")
    if path != "/things" and not file.exists():
        file.write_bytes(b"\x00")

    response = site.get(path)

    assert response.status_code == 200
    assert response.headers["content-type"] == content_type


def test_the_hashed_assets_are_cached_for_good_and_the_rest_is_asked_again(
    site: TestClient,
) -> None:
    assert site.get(SCRIPT_PATH).headers["cache-control"] == HASHED_ASSETS_CACHE
    assert site.get("/").headers["cache-control"] == UNHASHED_CACHE
    assert site.get("/favicon.svg").headers["cache-control"] == UNHASHED_CACHE
    assert site.get("/things").headers["cache-control"] == UNHASHED_CACHE


def test_an_unchanged_file_is_not_sent_again(site: TestClient) -> None:
    first = site.get("/")

    again = site.get("/", headers={"If-None-Match": first.headers["etag"]})

    assert again.status_code == 304


def test_a_script_goes_compressed_and_unchanged_is_not_sent_again(
    site: TestClient, build: Path
) -> None:
    script = "console.log('a line of the app');\n" * 100
    (build / "assets" / "index-Dy3e4f5a.js").write_text(script)

    first = site.get("/assets/index-Dy3e4f5a.js", headers={"Accept-Encoding": "gzip"})
    again = site.get(
        "/assets/index-Dy3e4f5a.js",
        headers={"Accept-Encoding": "gzip", "If-None-Match": first.headers["etag"]},
    )

    assert (first.status_code, first.text) == (200, script)
    assert first.headers["content-encoding"] == "gzip"
    assert int(first.headers["content-length"]) < len(script) / 10
    assert again.status_code == 304


@pytest.mark.parametrize(
    "path",
    [
        "/things",
        "/things/",
        "/settings",
        "/before-you-buy",
        "/item/7d3f0a52-9c1e-4b8a-a1f2-3c4d5e6f7a8b",
        # FastAPI's docs, which the backend does not serve beside the frontend
        "/docs",
    ],
)
def test_an_app_route_gets_the_page_and_the_app_routes_itself(site: TestClient, path: str) -> None:
    response = site.get(path)

    assert (response.status_code, response.text) == (200, INDEX)
    assert response.headers["content-type"].startswith("text/html")


def test_a_head_request_gets_the_page_without_its_body(site: TestClient) -> None:
    response = site.head("/things")

    assert response.status_code == 200
    assert response.content == b""


@pytest.mark.parametrize("path", ["/assets/index-old.js", "/robots.txt", "/apple-touch-icon.png"])
def test_a_file_that_the_build_lacks_gets_404(site: TestClient, path: str) -> None:
    assert site.get(path).status_code == 404


@pytest.mark.parametrize(
    "path", ["/%2e%2e/secret.txt", "/..%2fsecret.txt", "/assets/../../secret.txt"]
)
def test_nothing_outside_the_build_is_served(site: TestClient, path: str) -> None:
    response = site.get(path)

    assert response.status_code == 404
    assert "not for the site" not in response.text


def test_a_link_out_of_the_build_is_not_followed(site: TestClient, build: Path) -> None:
    (build / "link.txt").symlink_to(build.parent / "secret.txt")

    response = site.get("/link.txt")

    assert response.status_code == 404
    assert "not for the site" not in response.text


@pytest.mark.parametrize("path", ["/api", "/api/", "/api/nothing", "/api/things"])
def test_an_unknown_api_path_stays_a_json_404(site: TestClient, path: str) -> None:
    response = site.get(path)

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/json"


def test_a_route_keeps_its_methods(site: TestClient) -> None:
    assert site.post("/api/health").status_code == 405
    assert site.post("/things").status_code == 405
    assert site.delete("/").status_code == 405


@pytest.mark.parametrize("path", ["/", SCRIPT_PATH, "/things", "/api/health", "/api/nothing"])
def test_every_response_carries_the_sites_policy(site: TestClient, path: str) -> None:
    headers = site.get(path).headers

    assert headers["content-security-policy"] == CONTENT_SECURITY_POLICY
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_without_https_no_response_asks_for_https(site: TestClient) -> None:
    # localhost, where a browser would ignore it anyway
    assert "strict-transport-security" not in site.get("/").headers


@pytest.mark.parametrize("path", ["/", SCRIPT_PATH, "/api/health", "/api/nothing"])
def test_under_an_https_base_url_every_response_asks_for_https_for_a_year(
    make_settings: Callable[..., Settings], build: Path, path: str
) -> None:
    app = without_accounts(
        create_app(make_settings(static_dir=build, base_url="https://loot.example.com"))
    )
    with TestClient(app, base_url="https://loot.example.com") as client:
        response = client.get(path)

    assert response.headers["strict-transport-security"] == "max-age=31536000"


@pytest.mark.parametrize("host", ["attacker.example", "loot.example.com.attacker.example"])
def test_the_files_of_the_build_answer_any_host(site: TestClient, host: str) -> None:
    # They hold nothing of an account; the API that the page calls refuses the host.
    assert site.get("/", headers={"Host": host}).status_code == 200
    assert site.get("/api/nothing", headers={"Host": host}).status_code == 400


def test_the_policy_lets_the_page_connect_to_its_own_origin_alone() -> None:
    directives = dict(part.split(" ", 1) for part in CONTENT_SECURITY_POLICY.split("; "))

    assert directives["connect-src"] == "'self'"
    assert directives["script-src"] == "'self'"
    assert directives["frame-ancestors"] == "'none'"


def test_without_static_dir_the_backend_serves_no_frontend(client: TestClient) -> None:
    page = client.get("/")
    docs = client.get("/docs")

    assert page.status_code == 404
    assert "content-security-policy" not in page.headers
    # In development the API's docs stay where they were.
    assert docs.status_code == 200
    assert "swagger" in docs.text.lower()


def test_a_static_dir_without_a_build_stops_the_app(
    make_settings: Callable[..., Settings], tmp_path: Path
) -> None:
    with pytest.raises(RuntimeError, match="does not exist"):
        create_app(make_settings(static_dir=tmp_path / "missing"))
