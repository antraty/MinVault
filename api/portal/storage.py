"""Couche d'accès S3 du portail MinVault."""

from __future__ import annotations

import tempfile
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    ReadTimeoutError,
)
from fastapi import HTTPException, UploadFile, status

from .config import Settings
from .metrics import PortalMetrics

MAX_KEY_BYTES = 1024
DEFAULT_LIST_PAGE_SIZE = 100
UPLOAD_CHUNK_BYTES = 1024 * 1024
SPOOL_MAX_BYTES = 8 * 1024 * 1024


def validate_object_key(key: str) -> str:
    """Valide une clé S3 (non vide, sans segment '..', <= 1024 octets)."""
    if not key or key.startswith("/") or "\x00" in key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="clé invalide",
        )
    if len(key.encode("utf-8")) > MAX_KEY_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="clé invalide",
        )
    if ".." in key.split("/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="clé invalide",
        )
    return key


def _build_s3_client(settings: Settings, endpoint_url: str) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region,
        config=Config(
            s3={"addressing_style": "path"},
            signature_version="s3v4",
            request_checksum_calculation="when_required",
        ),
    )


class PortalStorage:
    """Opérations S3 du portail via un client interne et un client de signature."""

    def __init__(
        self,
        settings: Settings,
        metrics: PortalMetrics,
        internal_client: Any = None,
        presign_client: Any = None,
    ) -> None:
        self._settings = settings
        self._metrics = metrics
        self._internal = (
            internal_client
            if internal_client is not None
            else _build_s3_client(settings, settings.internal_s3_endpoint)
        )
        self._presign = (
            presign_client
            if presign_client is not None
            else _build_s3_client(settings, settings.public_s3_endpoint)
        )

    @property
    def metrics(self) -> PortalMetrics:
        return self._metrics

    def _raise_for_s3_error(self, operation: str, exc: Exception) -> None:
        self._metrics.s3_errors.labels(operation=operation).inc()
        if isinstance(exc, ClientError):
            error = exc.response.get("Error", {})
            code = str(error.get("Code", ""))
            http_status = exc.response.get("ResponseMetadata", {}).get(
                "HTTPStatusCode"
            )
            if code in ("NoSuchKey", "NoSuchVersion", "404") or http_status == 404:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="objet introuvable",
                ) from exc
            if code in (
                "AccessDenied",
                "SignatureDoesNotMatch",
                "InvalidAccessKeyId",
                "AllAccessDisabled",
            ):
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="erreur d'authentification stockage",
                ) from exc
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="erreur du service de stockage",
            ) from exc
        if isinstance(exc, (ConnectTimeoutError, ReadTimeoutError)):
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="délai d'attente stockage dépassé",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="erreur de communication stockage",
        ) from exc

    def list_objects(
        self,
        bucket: str,
        prefix: str = "",
        continuation_token: str | None = None,
        max_keys: int = DEFAULT_LIST_PAGE_SIZE,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "Bucket": bucket,
            "MaxKeys": max_keys,
        }
        if prefix:
            params["Prefix"] = prefix
        if continuation_token:
            params["ContinuationToken"] = continuation_token

        try:
            response = self._internal.list_objects_v2(**params)
        except (ClientError, BotoCoreError) as exc:
            self._raise_for_s3_error("list_objects", exc)

        items = [
            {
                "key": obj["Key"],
                "size": obj["Size"],
                "last_modified": obj["LastModified"].isoformat(),
                "etag": str(obj.get("ETag", "")).strip('"'),
            }
            for obj in response.get("Contents", [])
        ]
        return {
            "bucket": bucket,
            "prefix": prefix,
            "items": items,
            "is_truncated": bool(response.get("IsTruncated", False)),
            "next_continuation_token": response.get("NextContinuationToken"),
        }

    def presign_download_url(self, bucket: str, key: str) -> str:
        """Signe une URL GET sans requête réseau (usage rendu liste)."""
        validate_object_key(key)
        try:
            return str(
                self._presign.generate_presigned_url(
                    ClientMethod="get_object",
                    Params={"Bucket": bucket, "Key": key},
                    ExpiresIn=self._settings.presign_ttl_seconds,
                )
            )
        except (ClientError, BotoCoreError) as exc:
            self._raise_for_s3_error("presign_download_url", exc)
            raise  # pragma: no cover

    def generate_download_url(self, bucket: str, key: str) -> dict[str, Any]:
        """Vérifie l'existence de l'objet puis génère une URL pré-signée."""
        validate_object_key(key)
        try:
            self._internal.head_object(Bucket=bucket, Key=key)
        except (ClientError, BotoCoreError) as exc:
            self._raise_for_s3_error("head_object", exc)

        return {
            "url": self.presign_download_url(bucket, key),
            "expires_in": self._settings.presign_ttl_seconds,
        }

    async def upload_file(
        self,
        bucket: str,
        file: UploadFile,
        key: str | None = None,
    ) -> dict[str, Any]:
        """Lit l'upload par blocs de 1 Mio et rejette en 413 au-delà du plafond."""
        raw_key = key.strip() if key is not None else ""
        if not raw_key:
            raw_key = (file.filename or "").strip()
        target_key = validate_object_key(raw_key)
        content_type = file.content_type or "application/octet-stream"

        total_bytes = 0
        with tempfile.SpooledTemporaryFile(
            max_size=SPOOL_MAX_BYTES, mode="w+b"
        ) as spool:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > self._settings.max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail="fichier trop volumineux",
                    )
                spool.write(chunk)

            spool.seek(0)
            try:
                response = self._internal.put_object(
                    Bucket=bucket,
                    Key=target_key,
                    Body=spool,
                    ContentLength=total_bytes,
                    ContentType=content_type,
                )
            except (ClientError, BotoCoreError) as exc:
                self._raise_for_s3_error("put_object", exc)

        self._metrics.upload_bytes.inc(total_bytes)
        return {
            "bucket": bucket,
            "key": target_key,
            "size": total_bytes,
            "content_type": content_type,
            "etag": str(response.get("ETag", "")).strip('"'),
            "version_id": response.get("VersionId"),
        }

    def list_object_versions(
        self,
        bucket: str,
        key: str,
        key_marker: str | None = None,
        version_id_marker: str | None = None,
        max_keys: int = DEFAULT_LIST_PAGE_SIZE,
    ) -> dict[str, Any]:
        """Liste les versions et marqueurs de suppression d'une clé."""
        target_key = validate_object_key(key)
        params: dict[str, Any] = {
            "Bucket": bucket,
            "Prefix": target_key,
            "MaxKeys": max_keys,
        }
        if key_marker:
            params["KeyMarker"] = key_marker
        if version_id_marker:
            params["VersionIdMarker"] = version_id_marker

        try:
            response = self._internal.list_object_versions(**params)
        except (ClientError, BotoCoreError) as exc:
            self._raise_for_s3_error("list_object_versions", exc)

        versions = [
            {
                "version_id": v["VersionId"],
                "last_modified": v["LastModified"].isoformat(),
                "size": v["Size"],
                "is_latest": bool(v.get("IsLatest", False)),
                "is_delete_marker": False,
                "restorable": True,
            }
            for v in response.get("Versions", [])
            if v.get("Key") == target_key
        ]
        versions.extend(
            {
                "version_id": m["VersionId"],
                "last_modified": m["LastModified"].isoformat(),
                "size": 0,
                "is_latest": bool(m.get("IsLatest", False)),
                "is_delete_marker": True,
                "restorable": False,
            }
            for m in response.get("DeleteMarkers", [])
            if m.get("Key") == target_key
        )
        versions.sort(
            key=lambda item: (item["last_modified"], item["is_latest"]),
            reverse=True,
        )

        return {
            "bucket": bucket,
            "key": target_key,
            "versions": versions,
            "is_truncated": bool(response.get("IsTruncated", False)),
            "next_key_marker": response.get("NextKeyMarker"),
            "next_version_id_marker": response.get("NextVersionIdMarker"),
        }

    def restore_version(
        self,
        bucket: str,
        key: str,
        version_id: str,
    ) -> dict[str, Any]:
        """Restaure une version de façon non destructive par copie vers la clé courante."""
        target_key = validate_object_key(key)
        target_version = version_id.strip()
        if not target_version:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="version_id invalide",
            )

        try:
            response = self._internal.copy_object(
                Bucket=bucket,
                Key=target_key,
                CopySource={
                    "Bucket": bucket,
                    "Key": target_key,
                    "VersionId": target_version,
                },
            )
        except (ClientError, BotoCoreError) as exc:
            self._raise_for_s3_error("copy_object", exc)

        return {
            "bucket": bucket,
            "key": target_key,
            "restored_from_version_id": target_version,
            "version_id": response.get("VersionId"),
            "etag": str(
                response.get("CopyObjectResult", {}).get("ETag", "")
            ).strip('"'),
        }
