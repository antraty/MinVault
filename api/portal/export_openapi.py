"""Exporte de manière déterministe le contrat OpenAPI du portail en YAML."""

from __future__ import annotations

import sys

import yaml

from .config import Settings
from .main import create_app


def export_openapi_yaml() -> str:
    settings = Settings(
        portal_user="portal",
        portal_password="export-only-placeholder",
        s3_access_key="app-portal",
        s3_secret_key="export-only-placeholder",
        public_s3_endpoint="https://s3.localhost:8443",
        public_url="https://portal.localhost:8443",
        internal_s3_endpoint="http://minio1:9000",
        allowed_buckets=frozenset({"documents", "media"}),
        max_upload_bytes=104857600,
        presign_ttl_seconds=300,
        s3_region="us-east-1",
    )
    app = create_app(settings)
    schema = app.openapi()
    return yaml.safe_dump(schema, sort_keys=True, allow_unicode=True)


def main() -> int:
    sys.stdout.write(export_openapi_yaml())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
