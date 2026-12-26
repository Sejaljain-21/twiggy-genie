"""Passwords and access tokens. A token is shown once and stored only as its SHA-256."""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.db.models import AccessToken, User

Kind = Literal["session", "mcp", "eval", "genie", "oauth", "oauth_refresh"]

_LIFETIME: dict[Kind, timedelta] = {
    "session": timedelta(days=14),
    "mcp": timedelta(days=90),
    "eval": timedelta(days=14),
    "genie": timedelta(minutes=10),
    "oauth": timedelta(hours=1),
    "oauth_refresh": timedelta(days=60),
}

FOR_ASSISTANTS: tuple[Kind, ...] = ("mcp", "eval", "genie", "oauth")
"""Kinds that open /mcp. A browser's session cookie is not one of them."""


def sha256(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


async def issue(
    db: AsyncSession, user_id: UUID, kind: Kind, label: str = "", client_id: str | None = None
) -> tuple[str, AccessToken]:
    row = AccessToken(user_id=user_id, kind=kind, label=label, client_id=client_id)
    secret = renew(row)
    db.add(row)
    await db.flush()
    return secret, row


def renew(row: AccessToken) -> str:
    """Gives a token a new secret and its full lifetime. The old secret stops working."""
    secret = "twg_" + secrets.token_urlsafe(32)
    row.token_hash = sha256(secret)
    row.expires_at = datetime.now(UTC) + _LIFETIME[row.kind]  # pyright: ignore[reportArgumentType]
    return secret


@dataclass(frozen=True)
class Caller:
    user: User
    token: AccessToken


async def verify(db: AsyncSession, secret: str, kinds: tuple[Kind, ...]) -> Caller | None:
    now = datetime.now(UTC)
    found = await db.execute(
        select(User, AccessToken)
        .join(AccessToken, AccessToken.user_id == User.id)
        .where(AccessToken.token_hash == sha256(secret), AccessToken.kind.in_(kinds), AccessToken.expires_at > now)
    )
    row = found.first()
    if row is None:
        return None
    user, token = row
    # "Last used" only needs to be roughly right, so it is written at most once a minute.
    if token.last_used_at is None or token.last_used_at < now - timedelta(minutes=1):
        # A plain update, so a token that is taken away at this moment is no error.
        await db.execute(update(AccessToken).where(AccessToken.id == token.id).values(last_used_at=now))
    return Caller(user, token)


async def revoke(db: AsyncSession, secret: str) -> None:
    await db.execute(delete(AccessToken).where(AccessToken.token_hash == sha256(secret)))


# ── Passwords ───────────────────────────────────────────────────────────────

_SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT).hex()}"


def check_password(password: str, stored: str | None) -> bool:
    """Takes the same time for an unknown account, so the answer does not say which emails exist."""
    _, salt, expected = (stored or _NOBODY).split("$")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **_SCRYPT).hex()
    return hmac.compare_digest(actual, expected)


_NOBODY = f"scrypt${'00' * 16}${'00' * 64}"
