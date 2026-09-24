import httpx
import pytest
import respx
from fastapi.testclient import TestClient

FRONTEND_ORIGIN = "http://localhost:5173"


def preflight(client: TestClient, origin: str, method: str = "POST") -> httpx.Response:
    return client.options(
        "/api/health",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization, content-type, x-requested-with",
        },
    )


def test_health_returns_ok_without_outbound_calls(client: TestClient) -> None:
    # respx rejects any outbound httpx request that the test did not mock.
    with respx.mock:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "DELETE"])
def test_preflight_from_allowed_origin_succeeds(client: TestClient, method: str) -> None:
    response = preflight(client, FRONTEND_ORIGIN, method)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert method in response.headers["access-control-allow-methods"]
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed
    assert "content-type" in allowed
    assert "x-requested-with" in allowed


def test_preflight_from_other_origin_is_rejected(client: TestClient) -> None:
    response = preflight(client, "https://example.com")

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
