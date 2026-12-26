"""Signing in for assistants such as Claude: OAuth 2.1, as the MCP specification asks for it.

The MCP SDK answers the requests and does the checks: PKCE, the redirect address, the assistant's secret. This file
remembers who registered, lets the user decide on a page of ours, and hands out the tokens.
"""

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from mcp.server.auth import provider as sdk
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.db.engine import Sessions
from twiggy.db.models import AccessToken, OAuthClient, OAuthRequest, User
from twiggy.domain.errors import Refusal
from twiggy.domain.labels import safe_label
from twiggy.settings import Settings
from twiggy.tokens import issue, renew, sha256, verify

ANSWER_WITHIN = timedelta(minutes=10)
CODE_LASTS = timedelta(minutes=5)

_THIS_COMPUTER = ("localhost", "127.0.0.1", "[::1]")
_RUNS_IN_OUR_PAGE = ("javascript", "data", "vbscript", "blob", "file", "about")


class SignIn(sdk.OAuthAuthorizationServerProvider[sdk.AuthorizationCode, sdk.RefreshToken, sdk.AccessToken]):
    def __init__(self, sessions: Sessions, settings: Settings) -> None:
        self._sessions, self._settings = sessions, settings

    # ── Registering, and asking the user ────────────────────────────────────

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        if not all(map(_may_send_user_to, client_info.redirect_uris or [])):
            raise sdk.RegistrationError(
                "invalid_redirect_uri", "Use https, an address on the user's computer, or an app's own scheme."
            )
        async with self._sessions.begin() as db:
            db.add(OAuthClient(id=client_info.client_id, info=client_info.model_dump(mode="json", exclude_none=True)))

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        async with self._sessions() as db:
            client = await db.get(OAuthClient, client_id)
        return OAuthClientInformationFull.model_validate(client.info) if client else None

    async def authorize(self, client: OAuthClientInformationFull, params: sdk.AuthorizationParams) -> str:
        # Another server could claim that we sign its users in. It would then be sent a token that opens Twiggy.
        if params.resource and params.resource.rstrip("/") != self._settings.mcp_url:
            raise sdk.AuthorizeError("invalid_target", f"Twiggy only signs people in to {self._settings.mcp_url}.")
        request = OAuthRequest(
            id=secrets.token_urlsafe(24),
            client_id=client.client_id,
            params=params.model_dump(mode="json"),
            expires_at=datetime.now(UTC) + ANSWER_WITHIN,
        )
        async with self._sessions.begin() as db:
            db.add(request)
        return f"{self._settings.public_url.rstrip('/')}/connect/allow?request={request.id}"

    # ── Swapping the code for tokens ────────────────────────────────────────

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> sdk.AuthorizationCode | None:
        async with self._sessions() as db:
            request = await db.scalar(select(OAuthRequest).where(OAuthRequest.code_hash == sha256(authorization_code)))
        if request is None:
            return None
        return sdk.AuthorizationCode.model_validate(
            request.params
            | {
                "code": authorization_code,
                "client_id": request.client_id,
                "subject": str(request.user_id),
                "expires_at": request.expires_at.timestamp(),
                "scopes": [],
            }
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: sdk.AuthorizationCode
    ) -> OAuthToken:
        user_id = UUID(authorization_code.subject)
        async with self._sessions.begin() as db:
            code = OAuthRequest.code_hash == sha256(authorization_code.code)
            if not await db.scalar(delete(OAuthRequest).where(code).returning(OAuthRequest.id)):
                raise sdk.TokenError("invalid_grant", "This code has already been used.")
            # Signing in again replaces the old connection.
            await db.execute(
                delete(AccessToken).where(AccessToken.user_id == user_id, AccessToken.client_id == client.client_id)
            )
            return await _tokens_for(db, user_id, client)

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> sdk.RefreshToken | None:
        async with self._sessions.begin() as db:
            caller = await verify(db, refresh_token, ("oauth_refresh",))
        if caller is None or caller.token.client_id is None:
            return None
        return sdk.RefreshToken(
            token=refresh_token, client_id=caller.token.client_id, subject=str(caller.user.id), scopes=[]
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: sdk.RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        """Each refresh token works once. If a thief is faster, the real assistant is refused here and has to ask the
        user to sign in again, and that ends the thief's connection too."""
        async with self._sessions.begin() as db:
            old = AccessToken.token_hash == sha256(refresh_token.token)
            row = await db.scalar(select(AccessToken).where(old).with_for_update())
            if row is None:
                raise sdk.TokenError("invalid_grant", "This refresh token has already been used.")
            return await _tokens_for(db, UUID(refresh_token.subject), client, row)


def _may_send_user_to(address: AnyUrl) -> bool:
    if address.scheme == "http":
        return address.host in _THIS_COMPUTER
    return address.scheme not in _RUNS_IN_OUR_PAGE


async def _tokens_for(
    db: AsyncSession, user_id: UUID, client: OAuthClientInformationFull, connection: AccessToken | None = None
) -> OAuthToken:
    """The refresh token stands for the connection in the user's list, so it keeps its row when it is renewed."""
    name, id = _name_of(client), client.client_id
    access, row = await issue(db, user_id, "oauth", name, id)
    refresh = renew(connection) if connection else (await issue(db, user_id, "oauth_refresh", name, id))[0]
    lasts = row.expires_at - datetime.now(UTC)
    return OAuthToken(access_token=access, refresh_token=refresh, expires_in=int(lasts.total_seconds()))


def _name_of(client: OAuthClientInformationFull) -> str:
    return safe_label(client.client_name or "", "An assistant", 40)


# ── The page that asks the user ─────────────────────────────────────────────


@dataclass(frozen=True)
class Question:
    """What the user should know before allowing it. The assistant chose its own name, so the address counts more."""

    client_name: str
    redirect_host: str
    is_local: bool


async def question(db: AsyncSession, request_id: str) -> Question:
    request, client = await _open_request(db, request_id)
    address = AnyUrl(request.params["redirect_uri"])
    on_the_web = address.scheme in ("http", "https")
    return Question(
        client_name=_name_of(client),
        redirect_host=address.host or "" if on_the_web else f"{address.scheme}:",
        is_local=address.scheme != "https",
    )


async def answer(db: AsyncSession, request_id: str, user: User, allow: bool) -> str:
    """Returns the address that takes the user back to the assistant, with a one-time code or a refusal."""
    request, _ = await _open_request(db, request_id)
    back, state = request.params["redirect_uri"], request.params["state"]
    if not allow:
        await db.delete(request)
        return sdk.construct_redirect_uri(back, error="access_denied", state=state)
    code = secrets.token_urlsafe(32)
    request.user_id, request.code_hash = user.id, sha256(code)
    request.expires_at = datetime.now(UTC) + CODE_LASTS
    return sdk.construct_redirect_uri(back, code=code, state=state)


async def _open_request(db: AsyncSession, request_id: str) -> tuple[OAuthRequest, OAuthClientInformationFull]:
    found = await db.execute(
        select(OAuthRequest, OAuthClient)
        .join(OAuthClient, OAuthClient.id == OAuthRequest.client_id)
        .where(
            OAuthRequest.id == request_id,
            OAuthRequest.code_hash.is_(None),
            OAuthRequest.expires_at > datetime.now(UTC),
        )
        .with_for_update(of=OAuthRequest)
    )
    if (row := found.first()) is None:
        raise Refusal("NOT_FOUND", "This request has run out. Connect from your assistant again.")
    return row[0], OAuthClientInformationFull.model_validate(row[1].info)
