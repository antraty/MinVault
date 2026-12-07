"""Configuration typée du portail, validée au démarrage."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

DEFAULT_ALLOWED_BUCKETS = ("documents", "media")
DEFAULT_MAX_UPLOAD_BYTES = 100 * 1024 * 1024
DEFAULT_PRESIGN_TTL_SECONDS = 300
DEFAULT_S3_REGION = "us-east-1"
DEFAULT_INTERNAL_S3_ENDPOINT = "http://minio1:9000"
DEFAULT_S3_ACCESS_KEY = "app-portal"
DEFAULT_PUBLIC_URL = "https://portal.localhost:8443"


class ConfigurationError(RuntimeError):
    """Levée lorsqu'un réglage requis est absent ou invalide."""


def _require(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ConfigurationError(f"{name} est requis")
    return value


def _positive_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} doit être un entier") from exc
    if value <= 0:
        raise ConfigurationError(f"{name} doit être strictement positif")
    return value


@dataclass(frozen=True)
class Settings:
    """Réglages immuables du portail."""

    portal_user: str
    portal_password: str
    s3_access_key: str
    s3_secret_key: str
    public_s3_endpoint: str
    public_url: str
    internal_s3_endpoint: str
    allowed_buckets: frozenset[str]
    max_upload_bytes: int
    presign_ttl_seconds: int
    s3_region: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        source = os.environ if env is None else env
        buckets_raw = source.get("PORTAL_ALLOWED_BUCKETS", "").strip()
        if not buckets_raw:
            buckets_raw = " ".join(DEFAULT_ALLOWED_BUCKETS)
        buckets = frozenset(
            part for part in buckets_raw.replace(",", " ").split() if part
        )
        if not buckets:
            raise ConfigurationError("PORTAL_ALLOWED_BUCKETS ne peut pas être vide")
        return cls(
            portal_user=_require(source, "PORTAL_USER"),
            portal_password=_require(source, "PORTAL_PASSWORD"),
            s3_access_key=DEFAULT_S3_ACCESS_KEY,
            s3_secret_key=_require(source, "APP_PORTAL_SECRET"),
            public_s3_endpoint=_require(
                source, "PORTAL_PUBLIC_S3_ENDPOINT"
            ).rstrip("/"),
            public_url=(
                source.get("PORTAL_PUBLIC_URL", "").strip()
                or DEFAULT_PUBLIC_URL
            ).rstrip("/"),
            internal_s3_endpoint=(
                source.get("MINIO_ENDPOINT", "").strip()
                or DEFAULT_INTERNAL_S3_ENDPOINT
            ).rstrip("/"),
            allowed_buckets=buckets,
            max_upload_bytes=_positive_int(
                source, "PORTAL_MAX_UPLOAD_BYTES", DEFAULT_MAX_UPLOAD_BYTES
            ),
            presign_ttl_seconds=_positive_int(
                source, "PORTAL_PRESIGN_TTL_SECONDS", DEFAULT_PRESIGN_TTL_SECONDS
            ),
            s3_region=(
                source.get("PORTAL_S3_REGION", "").strip() or DEFAULT_S3_REGION
            ),
        )
