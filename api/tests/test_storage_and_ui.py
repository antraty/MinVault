from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient


def test_list_files_with_prefix_and_pagination(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    modified = datetime(2026, 12, 7, 10, 0, 0, tzinfo=timezone.utc)
    s3_stub.add_response(
        "list_objects_v2",
        {
            "IsTruncated": True,
            "NextContinuationToken": "tok-page-2",
            "Contents": [
                {
                    "Key": "rapports/2026/bilan.pdf",
                    "Size": 4096,
                    "LastModified": modified,
                    "ETag": '"abc123"',
                }
            ],
        },
        {
            "Bucket": "documents",
            "Prefix": "rapports/",
            "ContinuationToken": "tok-page-1",
            "MaxKeys": 50,
        },
    )

    response = client.get(
        "/api/v1/files/documents",
        params={
            "prefix": "rapports/",
            "continuation_token": "tok-page-1",
            "max_keys": 50,
        },
        auth=auth,
    )
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "bucket": "documents",
        "prefix": "rapports/",
        "items": [
            {
                "key": "rapports/2026/bilan.pdf",
                "size": 4096,
                "last_modified": "2026-12-07T10:00:00+00:00",
                "etag": "abc123",
            }
        ],
        "is_truncated": True,
        "next_continuation_token": "tok-page-2",
    }
    s3_stub.assert_no_pending_responses()


def test_list_files_maps_s3_access_denied_to_502(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    s3_stub.add_client_error(
        "list_objects_v2",
        service_error_code="AccessDenied",
        service_message="Access Denied",
        http_status_code=403,
    )

    response = client.get("/api/v1/files/documents", auth=auth)
    assert response.status_code == 502
    assert response.json() == {"detail": "erreur d'authentification stockage"}
    s3_stub.assert_no_pending_responses()


def test_presigned_download_url_uses_public_endpoint_and_ttl(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    s3_stub.add_response(
        "head_object",
        {"ContentLength": 12, "ContentType": "text/plain"},
        {"Bucket": "documents", "Key": "dossier/rapport.txt"},
    )

    response = client.get(
        "/api/v1/files/documents/dossier/rapport.txt/download-url",
        auth=auth,
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["expires_in"] == 300
    assert payload["url"].startswith(
        "https://s3.localhost:8443/documents/dossier/rapport.txt?"
    )
    parsed = urlparse(payload["url"])
    qs = parse_qs(parsed.query)
    assert qs["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]
    assert qs["X-Amz-Expires"] == ["300"]
    assert qs["X-Amz-Credential"][0].startswith("app-portal/")
    s3_stub.assert_no_pending_responses()


def test_presigned_download_url_returns_404_when_missing(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    s3_stub.add_client_error(
        "head_object",
        service_error_code="NoSuchKey",
        service_message="Not Found",
        http_status_code=404,
    )

    response = client.get(
        "/api/v1/files/documents/absent.txt/download-url",
        auth=auth,
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "objet introuvable"}
    s3_stub.assert_no_pending_responses()


@pytest.mark.parametrize("bad_key", ["%2e%2e/secret.txt", "a/%2e%2e/b"])
def test_presigned_download_url_rejects_parent_traversal(
    client: TestClient, auth: tuple[str, str], bad_key: str
) -> None:
    response = client.get(
        f"/api/v1/files/documents/{bad_key}/download-url",
        auth=auth,
    )
    assert response.status_code == 400
    assert response.json() == {"detail": "clé invalide"}


@pytest.mark.parametrize(
    "bad_key", ["", "/leading.txt", "..", "a/../b", "x" * 1025]
)
def test_validate_object_key_rejects_invalid_keys(bad_key: str) -> None:
    from fastapi import HTTPException
    from portal.storage import validate_object_key

    with pytest.raises(HTTPException) as exc_info:
        validate_object_key(bad_key)
    assert exc_info.value.status_code == 400


def test_ui_root_requires_auth_and_redirects(
    client: TestClient, auth: tuple[str, str]
) -> None:
    unauth = client.get("/ui", follow_redirects=False)
    assert unauth.status_code == 401

    resp = client.get("/ui", auth=auth, follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/ui/files/documents"


def test_ui_files_renders_escaped_keys_and_presigned_links(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    modified = datetime(2026, 12, 7, 10, 0, 0, tzinfo=timezone.utc)
    xss_key = "<script>alert(1)</script>.txt"
    s3_stub.add_response(
        "list_objects_v2",
        {
            "IsTruncated": False,
            "Contents": [
                {
                    "Key": xss_key,
                    "Size": 42,
                    "LastModified": modified,
                    "ETag": '"etag1"',
                }
            ],
        },
        {"Bucket": "documents", "MaxKeys": 100},
    )

    resp = client.get("/ui/files/documents", auth=auth)
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "<script>alert(1)</script>" not in resp.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;.txt" in resp.text
    assert "https://s3.localhost:8443/documents/" in resp.text
    s3_stub.assert_no_pending_responses()


def test_ui_files_rejects_disallowed_bucket(
    client: TestClient, auth: tuple[str, str]
) -> None:
    resp = client.get("/ui/files/backups", auth=auth)
    assert resp.status_code == 400


def test_rw_portal_policy_has_no_delete_and_only_portal_buckets() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    policy = json.loads((repo_root / "minio/policies/rw-portal.json").read_text())
    actions = {
        action
        for stmt in policy["Statement"]
        for action in stmt["Action"]
    }
    resources = {
        res
        for stmt in policy["Statement"]
        for res in stmt["Resource"]
    }
    assert not any("Delete" in action for action in actions)
    assert "s3:ListAllMyBuckets" not in actions
    assert "s3:ListBucket" in actions
    assert "s3:ListBucketVersions" in actions
    assert "s3:GetObject" in actions
    assert "s3:GetObjectVersion" in actions
    assert "s3:PutObject" in actions
    assert resources == {
        "arn:aws:s3:::documents",
        "arn:aws:s3:::media",
        "arn:aws:s3:::documents/*",
        "arn:aws:s3:::media/*",
    }
