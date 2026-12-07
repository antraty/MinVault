from __future__ import annotations

import pytest

from portal.config import ConfigurationError, Settings

MINIMAL_ENV = {
    "PORTAL_USER": "portal",
    "PORTAL_PASSWORD": "portal-unit-fixture",
    "APP_PORTAL_SECRET": "app-portal-test-secret",
    "PORTAL_PUBLIC_S3_ENDPOINT": "https://s3.localhost:8443/",
}


def test_from_env_applies_defaults() -> None:
    settings = Settings.from_env(MINIMAL_ENV)
    assert settings.portal_user == "portal"
    assert settings.s3_access_key == "app-portal"
    assert settings.s3_secret_key == "app-portal-test-secret"
    assert settings.public_s3_endpoint == "https://s3.localhost:8443"
    assert settings.public_url == "https://portal.localhost:8443"
    assert settings.allowed_buckets == frozenset({"documents", "media"})
    assert settings.max_upload_bytes == 104857600
    assert settings.presign_ttl_seconds == 300
    assert settings.s3_region == "us-east-1"
    assert settings.internal_s3_endpoint == "http://minio1:9000"


def test_from_env_parses_bucket_list() -> None:
    settings = Settings.from_env(
        {**MINIMAL_ENV, "PORTAL_ALLOWED_BUCKETS": "documents, media"}
    )
    assert settings.allowed_buckets == frozenset({"documents", "media"})


@pytest.mark.parametrize(
    "variable",
    [
        "PORTAL_USER",
        "PORTAL_PASSWORD",
        "APP_PORTAL_SECRET",
        "PORTAL_PUBLIC_S3_ENDPOINT",
    ],
)
def test_from_env_requires_mandatory_variables(variable: str) -> None:
    env = {key: value for key, value in MINIMAL_ENV.items() if key != variable}
    with pytest.raises(ConfigurationError):
        Settings.from_env(env)


def test_from_env_rejects_blank_allowlist() -> None:
    with pytest.raises(ConfigurationError):
        Settings.from_env({**MINIMAL_ENV, "PORTAL_ALLOWED_BUCKETS": "  ,  "})


@pytest.mark.parametrize("value", ["abc", "0", "-1"])
def test_from_env_rejects_invalid_upload_limit(value: str) -> None:
    with pytest.raises(ConfigurationError):
        Settings.from_env({**MINIMAL_ENV, "PORTAL_MAX_UPLOAD_BYTES": value})
