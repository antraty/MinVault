from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient
import pytest


def test_list_versions_paginated_filters_exact_key_and_marks_delete_markers(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    t1 = datetime(2026, 12, 7, 9, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 7, 10, 0, 0, tzinfo=timezone.utc)
    t3 = datetime(2026, 12, 7, 11, 0, 0, tzinfo=timezone.utc)

    s3_stub.add_response(
        "list_object_versions",
        {
            "IsTruncated": True,
            "NextKeyMarker": "dossier/doc.txt",
            "NextVersionIdMarker": "v1",
            "Versions": [
                {
                    "Key": "dossier/doc.txt",
                    "VersionId": "v2",
                    "IsLatest": False,
                    "LastModified": t2,
                    "Size": 200,
                },
                {
                    "Key": "dossier/doc.txt",
                    "VersionId": "v1",
                    "IsLatest": False,
                    "LastModified": t1,
                    "Size": 100,
                },
                {
                    "Key": "dossier/doc.txt.bak",
                    "VersionId": "v-other",
                    "IsLatest": True,
                    "LastModified": t3,
                    "Size": 999,
                },
            ],
            "DeleteMarkers": [
                {
                    "Key": "dossier/doc.txt",
                    "VersionId": "dm-1",
                    "IsLatest": True,
                    "LastModified": t3,
                }
            ],
        },
        {
            "Bucket": "documents",
            "Prefix": "dossier/doc.txt",
            "KeyMarker": "dossier/doc.txt",
            "VersionIdMarker": "v3",
            "MaxKeys": 25,
        },
    )

    resp = client.get(
        "/api/v1/files/documents/dossier/doc.txt/versions",
        params={
            "key_marker": "dossier/doc.txt",
            "version_id_marker": "v3",
            "max_keys": 25,
        },
        auth=auth,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["bucket"] == "documents"
    assert body["key"] == "dossier/doc.txt"
    assert body["is_truncated"] is True
    assert body["next_key_marker"] == "dossier/doc.txt"
    assert body["next_version_id_marker"] == "v1"
    assert [v["version_id"] for v in body["versions"]] == ["dm-1", "v2", "v1"]
    assert body["versions"][0]["is_delete_marker"] is True
    assert body["versions"][0]["restorable"] is False
    assert body["versions"][1]["restorable"] is True
    s3_stub.assert_no_pending_responses()


def test_restore_version_uses_exact_dict_copy_source(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    s3_stub.add_response(
        "copy_object",
        {
            "VersionId": "v3-restored",
            "CopyObjectResult": {"ETag": '"etag-v3"'},
        },
        {
            "Bucket": "documents",
            "Key": "dossier/doc.txt",
            "CopySource": {
                "Bucket": "documents",
                "Key": "dossier/doc.txt",
                "VersionId": "v1",
            },
        },
    )

    resp = client.post(
        "/api/v1/files/documents/dossier/doc.txt/restore",
        json={"version_id": "v1"},
        auth=auth,
        headers={"Origin": "https://portal.localhost:8443"},
    )
    assert resp.status_code == 200
    assert resp.json() == {
        "bucket": "documents",
        "key": "dossier/doc.txt",
        "restored_from_version_id": "v1",
        "version_id": "v3-restored",
        "etag": "etag-v3",
    }
    s3_stub.assert_no_pending_responses()


def test_restore_version_returns_404_for_missing_version(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    s3_stub.add_client_error(
        "copy_object",
        service_error_code="NoSuchVersion",
        service_message="The specified version does not exist.",
        http_status_code=404,
    )

    resp = client.post(
        "/api/v1/files/documents/doc.txt/restore",
        json={"version_id": "missing-v"},
        auth=auth,
    )
    assert resp.status_code == 404
    assert resp.json() == {"detail": "objet introuvable"}
    s3_stub.assert_no_pending_responses()


def test_versions_and_restore_reject_disallowed_bucket(
    client: TestClient, auth: tuple[str, str]
) -> None:
    assert (
        client.get("/api/v1/files/backups/a.txt/versions", auth=auth).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/files/backups/a.txt/restore",
            json={"version_id": "v1"},
            auth=auth,
        ).status_code
        == 400
    )


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Origin": "https://portal.localhost:8443", "Sec-Fetch-Site": "cross-site"},
    ],
)
def test_csrf_rejects_foreign_origin_or_cross_site_on_ui_posts(
    client: TestClient, auth: tuple[str, str], headers: dict[str, str]
) -> None:
    upload_resp = client.post(
        "/ui/files/documents",
        files={"file": ("note.txt", b"hello", "text/plain")},
        auth=auth,
        headers=headers,
        follow_redirects=False,
    )
    assert upload_resp.status_code == 403

    restore_resp = client.post(
        "/ui/files/documents/note.txt/restore",
        data={"version_id": "v1"},
        auth=auth,
        headers=headers,
        follow_redirects=False,
    )
    assert restore_resp.status_code == 403


def test_ui_versions_escapes_xss_and_hides_restore_on_delete_marker(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    t1 = datetime(2026, 12, 7, 10, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 7, 11, 0, 0, tzinfo=timezone.utc)
    xss_key = "<script>alert(1)</script>.txt"

    s3_stub.add_response(
        "list_object_versions",
        {
            "IsTruncated": False,
            "Versions": [
                {
                    "Key": xss_key,
                    "VersionId": "v1",
                    "IsLatest": False,
                    "LastModified": t1,
                    "Size": 12,
                }
            ],
            "DeleteMarkers": [
                {
                    "Key": xss_key,
                    "VersionId": "dm-1",
                    "IsLatest": True,
                    "LastModified": t2,
                }
            ],
        },
        {"Bucket": "documents", "Prefix": xss_key, "MaxKeys": 100},
    )

    resp = client.get(f"/ui/files/documents/{xss_key}/versions", auth=auth)
    assert resp.status_code == 200
    assert "<script>alert(1)</script>" not in resp.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;.txt" in resp.text
    assert "Marqueur de suppression" in resp.text
    assert "Non restaurable" in resp.text
    assert 'value="v1"' in resp.text
    assert 'value="dm-1"' not in resp.text
    s3_stub.assert_no_pending_responses()


def test_ui_restore_same_origin_redirects_with_message(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    s3_stub.add_response(
        "copy_object",
        {"VersionId": "v3", "CopyObjectResult": {"ETag": '"e3"'}},
        {
            "Bucket": "documents",
            "Key": "doc.txt",
            "CopySource": {
                "Bucket": "documents",
                "Key": "doc.txt",
                "VersionId": "v1",
            },
        },
    )

    resp = client.post(
        "/ui/files/documents/doc.txt/restore",
        data={"version_id": "v1"},
        auth=auth,
        headers={
            "Origin": "https://portal.localhost:8443",
            "Sec-Fetch-Site": "same-origin",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"].startswith(
        "/ui/files/documents/doc.txt/versions?message="
    )
    s3_stub.assert_no_pending_responses()


def test_ui_restore_special_key_redirect(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    s3_stub.add_response(
        "copy_object",
        {"VersionId": "v3", "CopyObjectResult": {"ETag": '"e3"'}},
        {
            "Bucket": "documents",
            "Key": "doc?#.txt",
            "CopySource": {
                "Bucket": "documents",
                "Key": "doc?#.txt",
                "VersionId": "v1",
            },
        },
    )

    resp = client.post(
        "/ui/files/documents/doc%3F%23.txt/restore",
        data={"version_id": "v1"},
        auth=auth,
        headers={
            "Origin": "https://portal.localhost:8443",
            "Sec-Fetch-Site": "same-origin",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"].startswith(
        "/ui/files/documents/doc%3F%23.txt/versions?message="
    )
    s3_stub.assert_no_pending_responses()

def test_api_restore_rejects_cross_origin(client, auth):
    response = client.post(
        "/api/v1/files/documents/doc.txt/restore",
        json={"version_id": "v1"}, auth=auth,
        headers={"Origin": "https://external.example"},
    )
    assert response.status_code == 403


def test_api_restore_requires_json(client, auth):
    response = client.post(
        "/api/v1/files/documents/doc.txt/restore",
        content='{"version_id":"v1"}', auth=auth,
        headers={"Content-Type": "text/plain"},
    )
    assert response.status_code == 415
