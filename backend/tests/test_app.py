import httpx
import respx
from fastapi.testclient import TestClient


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


def test_the_api_allows_no_other_origin(client: TestClient) -> None:
    # The frontend comes from the API's origin, so no CORS header lets another one in (ADR-0033).
    response = preflight(client, "http://localhost:5173")
    request = client.get("/api/health", headers={"Origin": "http://localhost:5173"})

    assert "access-control-allow-origin" not in response.headers
    assert "access-control-allow-origin" not in request.headers
    assert request.status_code == 200
