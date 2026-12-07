from __future__ import annotations

from fastapi.testclient import TestClient


def test_metrics_exposes_prometheus_text_format(client: TestClient) -> None:
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "minvault_portal_upload_bytes_total" in response.text
    assert "minvault_portal_s3_errors_total" in response.text


def test_metrics_record_requests_without_high_cardinality(
    client: TestClient, auth: tuple[str, str]
) -> None:
    secret_bucket = "bucket-tres-secret"
    client.get(f"/api/v1/files/{secret_bucket}", auth=auth)
    client.get("/health")

    body = client.get("/metrics").text

    assert "minvault_portal_requests_total" in body
    assert 'route="list_files"' in body
    assert 'route="health"' in body
    assert secret_bucket not in body


def test_metrics_are_hidden_from_openapi(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    assert "/metrics" not in schema["paths"]
    assert "/health" in schema["paths"]
