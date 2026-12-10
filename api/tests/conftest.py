from __future__ import annotations

import sys
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.stub import Stubber
import pytest
from fastapi.testclient import TestClient

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from portal.config import Settings  # noqa: E402
from portal.main import create_app  # noqa: E402
from portal.metrics import PortalMetrics  # noqa: E402
from portal.storage import PortalStorage  # noqa: E402

TEST_USER = "portal"
TEST_PASSWORD = "portal-unit-fixture"
TEST_S3_SECRET = "app-portal-test-secret"


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        portal_user=TEST_USER,
        portal_password=TEST_PASSWORD,
        s3_access_key="app-portal",
        s3_secret_key=TEST_S3_SECRET,
        public_s3_endpoint="https://s3.localhost:8443",
        public_url="https://portal.localhost:8443",
        internal_s3_endpoint="http://minio1:9000",
        allowed_buckets=frozenset({"documents", "media"}),
        max_upload_bytes=104857600,
        presign_ttl_seconds=300,
        s3_region="us-east-1",
    )


@pytest.fixture()
def s3_internal_client(settings: Settings):
    return boto3.client(
        "s3",
        endpoint_url=settings.internal_s3_endpoint,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region,
        config=Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
    )


@pytest.fixture()
def s3_stub(s3_internal_client):
    with Stubber(s3_internal_client) as stubber:
        yield stubber


@pytest.fixture()
def storage(settings: Settings, s3_internal_client) -> PortalStorage:
    return PortalStorage(
        settings=settings,
        metrics=PortalMetrics(),
        internal_client=s3_internal_client,
    )


@pytest.fixture()
def client(settings: Settings, storage: PortalStorage) -> TestClient:
    with TestClient(create_app(settings, storage=storage)) as test_client:
        yield test_client


@pytest.fixture()
def ui_client(
    settings: Settings, storage: PortalStorage, auth: tuple[str, str]
):
    with TestClient(
        create_app(settings, storage=storage), base_url=settings.public_url
    ) as test_client:
        response = test_client.post(
            "/login",
            data={"username": auth[0], "password": auth[1], "next": "/ui"},
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert "minvault_portal_session" in test_client.cookies
        yield test_client


@pytest.fixture()
def auth() -> tuple[str, str]:
    return (TEST_USER, TEST_PASSWORD)
