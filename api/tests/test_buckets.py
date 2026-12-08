from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("bucket", ["documents", "media"])
def test_allowed_buckets_pass_validation(
    client: TestClient, auth: tuple[str, str], s3_stub, bucket: str
) -> None:
    s3_stub.add_response(
        "list_objects_v2",
        {"IsTruncated": False, "Contents": []},
        {"Bucket": bucket, "MaxKeys": 100},
    )
    response = client.get(f"/api/v1/files/{bucket}", auth=auth)
    assert response.status_code == 200
    s3_stub.assert_no_pending_responses()


@pytest.mark.parametrize("bucket", ["logs", "backups", "inconnu"])
def test_disallowed_buckets_are_rejected(
    client: TestClient, auth: tuple[str, str], bucket: str
) -> None:
    response = client.get(f"/api/v1/files/{bucket}", auth=auth)
    assert response.status_code == 400
    assert response.json() == {"detail": "bucket non autorisé"}


def test_authentication_runs_before_bucket_validation(client: TestClient) -> None:
    response = client.get("/api/v1/files/logs")
    assert response.status_code == 401
