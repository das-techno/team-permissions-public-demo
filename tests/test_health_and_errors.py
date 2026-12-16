from httpx import AsyncClient

from app.utils.pagination import get_offset


async def test_health_and_readiness_endpoints(client: AsyncClient) -> None:
    root_health = await client.get("/health")
    assert root_health.status_code == 200
    assert root_health.json()["status"] == "healthy"
    assert "X-Request-ID" in root_health.headers
    assert root_health.headers["X-Content-Type-Options"] == "nosniff"
    assert root_health.headers["X-Frame-Options"] == "DENY"

    v1_health = await client.get("/api/v1/health")
    assert v1_health.status_code == 200

    ready = await client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"


async def test_request_id_propagated_when_valid(client: AsyncClient) -> None:
    resp = await client.get("/health", headers={"X-Request-ID": "req-123_abc"})
    assert resp.headers["X-Request-ID"] == "req-123_abc"

    invalid_resp = await client.get("/health", headers={"X-Request-ID": "bad\nheader"})
    assert invalid_resp.headers["X-Request-ID"] != "bad\nheader"


async def test_validation_error_does_not_echo_sensitive_input(
    client: AsyncClient,
) -> None:
    secret_password = "123"
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "company_name": "Acme Corp",
            "email": "admin@acme.com",
            "password": secret_password,
            "first_name": "Ada",
            "last_name": "Lovelace",
        },
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    for err in body["error"]["details"]["errors"]:
        assert "input" not in err


def test_pagination_get_offset() -> None:
    assert get_offset(0, 10) == 0
    assert get_offset(2, 50) == 50
    assert get_offset(2, 500) == 100
    assert get_offset(3, -5) == 2
