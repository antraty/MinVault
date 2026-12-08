"""Authentification HTTP Basic en temps constant."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from .config import Settings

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
        user_ok = secrets.compare_digest(
            credentials.username.encode("utf-8"),
            settings.portal_user.encode("utf-8"),
        )
        password_ok = secrets.compare_digest(
            credentials.password.encode("utf-8"),
            settings.portal_password.encode("utf-8"),
        )
        # Combinaison sans court-circuit : les deux comparaisons ont toujours lieu.
        if not (user_ok & password_ok):
            raise _unauthorized()
        return credentials.username

    return require_credentials
