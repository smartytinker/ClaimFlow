"""The hosted-demo reset endpoint must be invisible unless configured."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings


@pytest.fixture
def reset_token(monkeypatch: pytest.MonkeyPatch) -> str:
    token = "test-cron-secret-value"
    monkeypatch.setattr(get_settings(), "demo_reset_token", token)
    return token


def test_reset_is_not_found_without_configuration(client: TestClient) -> None:
    assert get_settings().demo_reset_token is None
    response = client.post(
        "/internal/demo/reset", headers={"Authorization": "Bearer x"}
    )
    assert response.status_code == 404


@pytest.mark.usefixtures("reset_token")
@pytest.mark.parametrize("header", [None, "Bearer wrong", "test-cron-secret-value"])
def test_reset_requires_exact_bearer_token(
    client: TestClient, header: str | None
) -> None:
    headers = {"Authorization": header} if header else {}
    assert client.get("/internal/demo/reset", headers=headers).status_code == 401


def test_reset_is_hidden_from_openapi(client: TestClient) -> None:
    assert "/internal/demo/reset" not in client.get("/openapi.json").json()["paths"]
