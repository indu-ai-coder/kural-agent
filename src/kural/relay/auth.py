"""Firebase ID-token verification and origin checks (CLAUDE.md §8 rule 3: before any Live session).

The raw uid never leaves this module: callers get `uid_hash = sha256(uid)[:12]`.
Tokens are never logged.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from typing import Protocol

from kural.shared.config import Settings


class AuthError(Exception):
    """The token is missing, invalid, expired or for another project."""


@dataclass(frozen=True)
class AuthUser:
    """The authenticated engineer, pseudonymised."""

    uid_hash: str


def uid_hash(uid: str) -> str:
    """Stable pseudonymous ID for storage and backends."""
    return hashlib.sha256(uid.encode("utf-8")).hexdigest()[:12]


class TokenVerifier(Protocol):
    async def verify(self, id_token: str) -> AuthUser: ...


class FirebaseVerifier:
    """Verifies Firebase ID tokens with firebase-admin (honours FIREBASE_AUTH_EMULATOR_HOST)."""

    def __init__(self, settings: Settings) -> None:
        import firebase_admin

        settings.export_emulator_env()
        name = "kural-relay"
        try:
            self._app = firebase_admin.get_app(name)
        except ValueError:
            self._app = firebase_admin.initialize_app(
                options={"projectId": settings.firebase_project_id}, name=name
            )

    async def verify(self, id_token: str) -> AuthUser:
        from firebase_admin import auth

        if not id_token:
            raise AuthError("missing token")
        try:  # firebase-admin is blocking: keep it off the event loop
            claims = await asyncio.to_thread(auth.verify_id_token, id_token, app=self._app)
        except Exception as exc:  # invalid, expired, wrong project, revoked, ...
            raise AuthError(type(exc).__name__) from None
        return AuthUser(uid_hash(claims["uid"]))


def origin_allowed(origin: str | None, allowed: list[str]) -> bool:
    """Browser origins must be listed in ALLOWED_ORIGINS; non-browser clients send none."""
    if origin is None:
        return True
    return origin.rstrip("/") in {a.rstrip("/") for a in allowed}
