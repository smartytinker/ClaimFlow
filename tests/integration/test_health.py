"""Integration tests for operational endpoints."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration


def test_liveness_returns_service_metadata(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["X-Request-ID"]
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "ClaimFlow"
    assert body["version"] == "0.1.0"
    assert body["environment"] == "test"


@pytest.mark.integration
def test_readiness_checks_database(client: TestClient) -> None:
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "up"}}


def test_root_links_to_docs_and_health(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["docs"] == "/docs"
    assert response.json()["health"] == "/health"


def test_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "trace-test-123"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "trace-test-123"


def test_openapi_schema_is_available(client: TestClient) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert response.json()["info"]["title"] == "ClaimFlow"
