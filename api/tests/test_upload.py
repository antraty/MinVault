from __future__ import annotations

from dataclasses import replace

import boto3
from botocore.config import Config
from botocore.stub import ANY, Stubber
from fastapi.testclient import TestClient
import pytest

from portal.config import Settings
from portal.main import create_app
from portal.metrics import PortalMetrics
from portal.storage import PortalStorage


def _make_limited_client(settings: Settings, max_bytes: int):
    limited = replace(settings, max_upload_bytes=max_bytes)
    s3_client = boto3.client(
        "s3",
        endpoint_url=limited.internal_s3_endpoint,
        aws_access_key_id=limited.s3_access_key,
        aws_secret_access_key=limited.s3_secret_key,
        region_name=limited.s3_region,
        config=Config(
            s3={"addressing_style": "path"},
            signature_version="s3v4",
            request_checksum_calculation="when_required",
        ),
    )
    stubber = Stubber(s3_client)
    storage = PortalStorage(
        settings=limited,
        metrics=PortalMetrics(),
        internal_client=s3_client,
    )
    app = create_app(limited, storage=storage)
    return app, stubber


def test_upload_nominal_uses_filename_and_propagates_content_type(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    payload = b"hello minvault"
    s3_stub.add_response(
        "put_object",
        {"ETag": '"etag-1"', "VersionId": "v1"},
        {
            "Bucket": "documents",
            "Key": "note.txt",
            "Body": ANY,
            "ContentLength": len(payload),
            "ContentType": "text/plain",
        },
    )

    resp = client.post(
        "/api/v1/files/documents",
        files={"file": ("note.txt", payload, "text/plain")},
        auth=auth,
    )
    assert resp.status_code == 201
    assert resp.json() == {
        "bucket": "documents",
        "key": "note.txt",
        "size": len(payload),
        "content_type": "text/plain",
        "etag": "etag-1",
        "version_id": "v1",
    }
    metrics_resp = client.get("/metrics")
    assert "minvault_portal_upload_bytes_total 14.0" in metrics_resp.text
    s3_stub.assert_no_pending_responses()


def test_upload_uses_explicit_key_over_filename(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    payload = b"pdf-bytes"
    s3_stub.add_response(
        "put_object",
        {"ETag": '"etag-2"'},
        {
            "Bucket": "media",
            "Key": "2026/rapports/bilan.pdf",
            "Body": ANY,
            "ContentLength": len(payload),
            "ContentType": "application/pdf",
        },
    )

    resp = client.post(
        "/api/v1/files/media",
        files={"file": ("local.pdf", payload, "application/pdf")},
        data={"key": "2026/rapports/bilan.pdf"},
        auth=auth,
    )
    assert resp.status_code == 201
    assert resp.json()["key"] == "2026/rapports/bilan.pdf"
    s3_stub.assert_no_pending_responses()


def test_upload_streams_multi_chunk_payload_above_1mib(
    settings: Settings, auth: tuple[str, str]
) -> None:
    payload = b"A" * (1_500_000)
    app, stubber = _make_limited_client(settings, max_bytes=2_000_000)
    with stubber:
        stubber.add_response(
            "put_object",
            {"ETag": '"etag-big"'},
            {
                "Bucket": "documents",
                "Key": "big.bin",
                "Body": ANY,
                "ContentLength": len(payload),
                "ContentType": "application/octet-stream",
            },
        )
        with TestClient(app) as limited_client:
            resp = limited_client.post(
                "/api/v1/files/documents",
                files={"file": ("big.bin", payload, "application/octet-stream")},
                auth=auth,
            )
        assert resp.status_code == 201
        assert resp.json()["size"] == len(payload)
        stubber.assert_no_pending_responses()


def test_upload_rejects_oversized_payload_with_413_without_s3_call(
    settings: Settings, auth: tuple[str, str]
) -> None:
    app, stubber = _make_limited_client(settings, max_bytes=10)
    with stubber, TestClient(app) as limited_client:
        resp = limited_client.post(
            "/api/v1/files/documents",
            files={"file": ("too-big.bin", b"0123456789ABCDEF", "application/octet-stream")},
            auth=auth,
        )
        assert resp.status_code == 413
        assert resp.json() == {"detail": "fichier trop volumineux"}
        stubber.assert_no_pending_responses()


def test_upload_rejects_oversized_chunked_payload_without_content_length(
    settings: Settings, auth: tuple[str, str]
) -> None:
    boundary = "----MinVaultBoundary"
    body_chunks = [
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="stream.bin"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8"),
        b"012345",
        b"6789AB",
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]

    def chunk_stream():
        yield from body_chunks

    app, stubber = _make_limited_client(settings, max_bytes=10)
    with stubber, TestClient(app) as limited_client:
        resp = limited_client.post(
            "/api/v1/files/documents",
            content=chunk_stream(),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            auth=auth,
        )
        assert resp.status_code == 413
        assert resp.json() == {"detail": "fichier trop volumineux"}
        stubber.assert_no_pending_responses()


@pytest.mark.parametrize("bad_key", ["../escape.txt", "a/../b", "/abs.txt"])
def test_upload_rejects_invalid_key(
    client: TestClient, auth: tuple[str, str], bad_key: str
) -> None:
    resp = client.post(
        "/api/v1/files/documents",
        files={"file": ("ok.txt", b"data", "text/plain")},
        data={"key": bad_key},
        auth=auth,
    )
    assert resp.status_code == 400
    assert resp.json() == {"detail": "clé invalide"}


@pytest.mark.parametrize("bucket", ["logs", "backups"])
def test_upload_rejects_disallowed_bucket(
    client: TestClient, auth: tuple[str, str], bucket: str
) -> None:
    resp = client.post(
        f"/api/v1/files/{bucket}",
        files={"file": ("ok.txt", b"data", "text/plain")},
        auth=auth,
    )
    assert resp.status_code == 400
    assert resp.json() == {"detail": "bucket non autorisé"}


def test_upload_maps_s3_error_to_502(
    client: TestClient, auth: tuple[str, str], s3_stub
) -> None:
    s3_stub.add_client_error(
        "put_object",
        service_error_code="AccessDenied",
        service_message="Access Denied",
        http_status_code=403,
    )
    resp = client.post(
        "/api/v1/files/documents",
        files={"file": ("ok.txt", b"data", "text/plain")},
        auth=auth,
    )
    assert resp.status_code == 502
    assert resp.json() == {"detail": "erreur d'authentification stockage"}
    s3_stub.assert_no_pending_responses()


def test_upload_requires_authentication(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/files/documents",
        files={"file": ("ok.txt", b"data", "text/plain")},
    )
    assert resp.status_code == 401


def test_ui_upload_redirects_with_message_and_renders_escaped_alert(
    ui_client: TestClient, s3_stub
) -> None:
    s3_stub.add_response(
        "put_object",
        {"ETag": '"etag-ui"'},
        {
            "Bucket": "documents",
            "Key": "<img src=x>.txt",
            "Body": ANY,
            "ContentLength": 4,
            "ContentType": "text/plain",
        },
    )
    post_resp = ui_client.post(
        "/ui/files/documents",
        files={"file": ("<img src=x>.txt", b"data", "text/plain")},
        follow_redirects=False,
    )
    assert post_resp.status_code == 303
    location = post_resp.headers["location"]
    assert location.startswith("/ui/files/documents?message=")

    s3_stub.add_response(
        "list_objects_v2",
        {"IsTruncated": False, "Contents": []},
        {"Bucket": "documents", "MaxKeys": 100},
    )
    get_resp = ui_client.get(location)
    assert get_resp.status_code == 200
    assert "<img src=x>" not in get_resp.text
    assert "&lt;img src=x&gt;.txt" in get_resp.text
    s3_stub.assert_no_pending_responses()


def test_ui_upload_oversized_redirects_with_error(
    settings: Settings, auth: tuple[str, str]
) -> None:
    app, stubber = _make_limited_client(settings, max_bytes=5)
    with stubber, TestClient(
        app, base_url="https://portal.localhost:8443"
    ) as limited_client:
        login = limited_client.post(
            "/login",
            data={"username": auth[0], "password": auth[1], "next": "/ui"},
            follow_redirects=False,
        )
        assert login.status_code == 303
        resp = limited_client.post(
            "/ui/files/documents",
            files={"file": ("big.bin", b"0123456789", "application/octet-stream")},
            follow_redirects=False,
        )
        assert resp.status_code == 303
        assert resp.headers["location"].startswith("/ui/files/documents?error=")
        stubber.assert_no_pending_responses()
