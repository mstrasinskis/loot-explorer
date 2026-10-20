"""The limit on a request's body, which comes before every check of the routes: a body larger
than the largest upload with its slack is refused by its Content-Length, and one sent without a
Content-Length once it grows past the limit, before the client header, the token or a form
field is read. No test here needs a database: nothing reaches a query."""

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import BODY_SLACK_BYTES, REQUEST_ID_HEADER, create_app
from app.mcp.server import MCP_PATH
from tests.helpers import CLIENT_HEADERS

MAX_UPLOAD_BYTES = 1000
LIMIT = MAX_UPLOAD_BYTES + BODY_SLACK_BYTES
TOO_LARGE = {
    "error": {
        "code": "request_too_large",
        "message": f"The request body is larger than {LIMIT} bytes.",
        "details": None,
        "categories": None,
    },
    "usage": None,
}


@pytest.fixture
def limited(make_settings: Callable[..., Settings]) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings(max_upload_bytes=MAX_UPLOAD_BYTES))) as client:
        yield client


def chunks(size: int) -> Iterator[bytes]:
    """A body of `size` bytes in pieces, which the client sends without a Content-Length."""
    for start in range(0, size, 8192):
        yield b"x" * min(8192, size - start)


def test_a_body_declared_too_large_is_refused_before_the_client_header(
    limited: TestClient,
) -> None:
    # Without the client header the route would answer 403, so the limit came first.
    response = limited.post(
        "/api/accounts",
        content=b"{" + b" " * LIMIT + b"}",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json() == TOO_LARGE
    assert REQUEST_ID_HEADER in response.headers


def test_a_body_at_the_limit_reaches_the_route(limited: TestClient) -> None:
    response = limited.post(
        "/api/accounts",
        content=b"{" + b" " * (LIMIT - 2) + b"}",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_a_body_without_a_length_is_cut_off_once_it_passes_the_limit(
    limited: TestClient,
) -> None:
    # A multipart form, which FastAPI would spool before the token check
    response = limited.post(
        "/api/recognize",
        content=chunks(LIMIT + 1),
        headers={**CLIENT_HEADERS, "Content-Type": "multipart/form-data; boundary=x"},
    )

    assert "content-length" not in {name.lower() for name in response.request.headers}
    assert response.status_code == 413
    assert response.json() == TOO_LARGE


def test_the_mcp_server_refuses_a_body_too_large_before_the_token_check(
    limited: TestClient,
) -> None:
    response = limited.post(
        MCP_PATH, content=b"x" * (LIMIT + 1), headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 413
    assert response.json() == TOO_LARGE
