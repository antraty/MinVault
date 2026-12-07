from __future__ import annotations

from fastapi.testclient import TestClient

PROTECTED_URL = "/api/v1/files/documents"


def test_protected_route_rejects_missing_credentials(client: TestClient) -> None:
    response = client.get(PROTECTED_URL)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == 'Basic realm="MinVault Portal"'


def test_protected_route_rejects_unknown_user(
    client: TestClient, auth: tuple[str, str]
) -> None:
    response = client.get(PROTECTED_URL, auth=("intrus", auth[1]))
    assert response.status_code == 401


def test_protected_route_rejects_wrong_password(
    client: TestClient, auth: tuple[str, str]
) -> None:
    response = client.get(PROTECTED_URL, auth=(auth[0], "mauvais-secret"))
    assert response.status_code == 401


def test_protected_route_accepts_valid_credentials(
    client: TestClient, auth: tuple[str, str]
) -> None:
    response = client.get(PROTECTED_URL, auth=auth)
    # T1 ne livre pas encore la liste : la route existe et l'auth est passée.
    assert response.status_code == 501


def test_health_is_public(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_metrics_is_public(client: TestClient) -> None:
    response = client.get("/metrics")
    assert response.status_code == 200
