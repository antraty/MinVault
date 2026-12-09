"""Authentification HTTP Basic en temps constant."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from .config import Settings

SESSION_COOKIE = "minvault_portal_session"
SESSION_TTL_SECONDS = 8 * 60 * 60

_basic = HTTPBasic(auto_error=False)

WWW_AUTHENTICATE = 'Basic realm="MinVault Portal"'


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="identifiants invalides",
        headers={"WWW-Authenticate": WWW_AUTHENTICATE},
    )


def build_auth_dependency(settings: Settings) -> Callable[..., str]:
    """Construit la dépendance d'authentification liée aux réglages donnés."""

    def require_credentials(
        credentials: Annotated[HTTPBasicCredentials | None, Depends(_basic)],
    ) -> str:
        if credentials is None:
            raise _unauthorized()
        if not credentials_are_valid(
            settings, credentials.username, credentials.password
        ):
            raise _unauthorized()
        return credentials.username

    return require_credentials


def credentials_are_valid(settings: Settings, username: str, password: str) -> bool:
    """Compare les identifiants du portail sans court-circuit."""
    user_ok = secrets.compare_digest(
        username.encode("utf-8"), settings.portal_user.encode("utf-8")
    )
    password_ok = secrets.compare_digest(
        password.encode("utf-8"), settings.portal_password.encode("utf-8")
    )
    return bool(user_ok & password_ok)


def create_session_token(settings: Settings, username: str) -> str:
    expires_at = int(time.time()) + SESSION_TTL_SECONDS
    payload = f"{username}|{expires_at}"
    signature = hmac.new(
        settings.s3_secret_key.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(
        payload.encode("utf-8") + signature
    ).decode("ascii").rstrip("=")


def session_username(settings: Settings, token: str | None) -> str | None:
    if not token:
        return None
    try:
        decoded = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        payload, signature = decoded[:-32], decoded[-32:]
        username_raw, expires_raw = payload.decode("utf-8").rsplit("|", 1)
        expected = hmac.new(
            settings.s3_secret_key.encode("utf-8"), payload, hashlib.sha256
        ).digest()
        if not hmac.compare_digest(signature, expected):
            return None
        if int(expires_raw) < int(time.time()):
            return None
        if not secrets.compare_digest(
            username_raw.encode("utf-8"), settings.portal_user.encode("utf-8")
        ):
            return None
        return username_raw
    except (ValueError, UnicodeDecodeError):
        return None
