from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from portal.config import Settings  # noqa: E402
from portal.main import create_app  # noqa: E402

TEST_USER = "portal"
TEST_PASSWORD = "portal-unit-fixture"


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        portal_user=TEST_USER,
        portal_password=TEST_PASSWORD,
        public_s3_endpoint="https://s3.localhost:8443",
        internal_s3_endpoint="http://minio1:9000",
        allowed_buckets=frozenset({"documents", "media"}),
        max_upload_bytes=104857600,
        presign_ttl_seconds=300,
        s3_region="us-east-1",
    )


@pytest.fixture()
def client(settings: Settings) -> TestClient:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture()
def auth() -> tuple[str, str]:
    return (TEST_USER, TEST_PASSWORD)
