"""Assistants that sign in with a browser. The official client does it as Claude does; the rest is done by hand."""

import base64
import hashlib
import secrets
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import httpx2
import pytest
from mcp import Client
from mcp.client.oauth import AuthorizationFailedError, BrowserAuth
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import update

from tests.conftest import browser
from twiggy.db.models import OAuthRequest

HERE = "http://localhost:3000"
CALLBACK = "http://localhost:4242/callback"


def query(url: str) -> dict[str, str]:
    return {name: values[0] for name, values in parse_qs(urlsplit(url).query).items()}


# ── With the official client ────────────────────────────────────────────────


@asynccontextmanager
async def assistant(app, person, allow=True):
    """An MCP client that knows nothing but our address. The person answers the question it brings up."""

    def http(**more) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url=HERE, timeout=30, **more)

    async def open_url(start: str) -> None:
        phone = await person.in_the_app()
        async with httpx.AsyncClient() as net:
            sign_in = (await net.get(start)).headers["location"]
            our_page = (await phone.get(sign_in)).headers["location"]
            assert our_page.startswith(f"{HERE}/connect/allow?request=")
            question = f"/api/oauth/requests/{query(our_page)['request']}"
            asked = (await phone.get(question)).json()
            assert asked == {"client_name": "Test assistant", "redirect_host": "127.0.0.1", "is_local": True}
            await net.get((await phone.post(question, json={"allow": allow})).json()["redirect_to"])

    auth = BrowserAuth("Test assistant", open_url=open_url, http_client_factory=http)
    async with http(auth=auth) as web, Client(streamable_http_client(f"{HERE}/mcp", http_client=web)) as client:
        yield client


async def test_an_assistant_signs_in_and_orders_for_this_person(app, new_person):
    someone = await new_person("jain", ("peanut",))
    async with assistant(app, someone) as client:
        added = await client.call_tool("add_to_cart", {"dish_id": "D2106"})
        assert not added.is_error, added
    assert await someone.cart() == {"D2106": 1}

    web = await someone.in_the_app()
    (connection,) = (await web.get("/api/connections")).json()["connections"]
    assert (connection["label"], connection["kind"]) == ("Test assistant", "oauth")
    assert connection["last_used_at"]
    added, _ = reversed((await web.get("/api/activity")).json()["calls"])
    assert (added["client"], added["tool"]) == ("Test assistant", "add_to_cart")


async def test_a_person_can_say_no(app, new_person):
    someone = await new_person()
    with pytest.raises(AuthorizationFailedError, match="access_denied"):
        async with assistant(app, someone, allow=False):
            pass


# ── By hand ─────────────────────────────────────────────────────────────────


class Knock:
    """The same steps one by one, to do them wrong."""

    def __init__(self, app) -> None:
        self.web = browser(app)
        self.verifier = secrets.token_urlsafe(48)
        self.client_id = ""

    async def register(self, redirect_uri: str = CALLBACK, **more: object) -> httpx.Response:
        form = {"redirect_uris": [redirect_uri], "token_endpoint_auth_method": "none", "client_name": "Knock"} | more
        response = await self.web.post("/register", json=form)
        self.client_id = response.json().get("client_id", "")
        return response

    async def authorize(self, **more: str) -> dict[str, str]:
        """What the address it is sent to says: our question, or an error."""
        challenge = base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode()).digest()).decode().rstrip("=")
        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": CALLBACK,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "abc",
            "resource": f"{HERE}/mcp",
        }
        return query((await self.web.get("/authorize", params=params | more)).headers["location"])

    async def allowed_by(self, person) -> str:
        question = (await self.authorize())["request"]
        answer = await (await person.in_the_app()).post(f"/api/oauth/requests/{question}", json={"allow": True})
        back = query(answer.json()["redirect_to"])
        assert back["state"] == "abc"
        return back["code"]

    async def swap(self, code: str, **more: str) -> httpx.Response:
        form = {"grant_type": "authorization_code", "code": code, "redirect_uri": CALLBACK} | more
        return await self.web.post("/token", data={"client_id": self.client_id, "code_verifier": self.verifier} | form)

    async def refresh(self, token: str) -> httpx.Response:
        form = {"grant_type": "refresh_token", "refresh_token": token, "client_id": self.client_id}
        return await self.web.post("/token", data=form)


@pytest.fixture
async def knock(app) -> Knock:
    knock = Knock(app)
    assert (await knock.register()).status_code == 201
    return knock


async def works(app, token: str) -> bool:
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "view_cart", "arguments": {}}}
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}
    return (await browser(app).post("/mcp", json=call, headers=headers)).status_code == 200


async def test_what_a_client_is_told_about_us(app):
    refused = await browser(app).post("/mcp", json={})
    assert refused.status_code == 401
    where = refused.headers["www-authenticate"]
    assert f'resource_metadata="{HERE}/.well-known/oauth-protected-resource/mcp"' in where
    resource = (await browser(app).get("/.well-known/oauth-protected-resource/mcp")).json()
    assert resource["resource"] == f"{HERE}/mcp"
    server = (await browser(app).get("/.well-known/oauth-authorization-server")).json()
    assert server["issuer"] == resource["authorization_servers"][0]
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert server["registration_endpoint"] == f"{HERE}/register"


@pytest.mark.parametrize(
    ("address", "fine"),
    [
        ("https://claude.ai/api/mcp/auth_callback", True),
        ("http://127.0.0.1:33418/", True),
        ("cursor://anysphere.cursor-mcp/oauth/callback", True),
        ("http://evil.example/callback", False),
        ("javascript:alert(document.cookie)", False),
        ("data:text/html,<script>alert(1)</script>", False),
    ],
)
async def test_where_people_may_be_sent(app, address, fine):
    assert (await Knock(app).register(address)).status_code == (201 if fine else 400)


async def test_a_code_works_once_and_only_for_who_asked(app, new_person, knock):
    someone = await new_person()
    code = await knock.allowed_by(someone)
    stranger = Knock(app)
    await stranger.register()
    assert (await stranger.swap(code, code_verifier=knock.verifier)).json()["error"] == "invalid_grant"
    assert (await knock.swap(code, code_verifier="x" * 43)).json()["error"] == "invalid_grant"
    tokens = (await knock.swap(code)).json()
    assert await works(app, tokens["access_token"])
    assert (await knock.swap(code)).json()["error"] == "invalid_grant"


async def let_time_pass(app, knock) -> None:
    """Sign-in uses the real clock, so the test moves the end of the request instead."""
    async with app.state.services.sessions.begin() as db:
        ended = datetime.now(UTC) - timedelta(seconds=1)
        await db.execute(update(OAuthRequest).where(OAuthRequest.client_id == knock.client_id).values(expires_at=ended))


async def test_a_code_does_not_last(app, new_person, knock):
    code = await knock.allowed_by(await new_person())
    await let_time_pass(app, knock)
    assert (await knock.swap(code)).json()["error"] == "invalid_grant"


async def test_a_question_does_not_stay_open(app, new_person, knock):
    question = f"/api/oauth/requests/{(await knock.authorize())['request']}"
    web = await (await new_person()).in_the_app()
    await let_time_pass(app, knock)
    assert (await web.get(question)).status_code == 404
    assert (await web.post(question, json={"allow": True})).status_code == 404


async def test_a_no_is_final(new_person, knock):
    question = f"/api/oauth/requests/{(await knock.authorize())['request']}"
    web = await (await new_person()).in_the_app()
    answer = await web.post(question, json={"allow": False})
    assert query(answer.json()["redirect_to"])["error"] == "access_denied"
    assert (await web.post(question, json={"allow": True})).status_code == 404


async def test_a_refresh_token_is_only_for_the_assistant_that_got_it(app, new_person, knock):
    tokens = (await knock.swap(await knock.allowed_by(await new_person()))).json()
    stranger = Knock(app)
    await stranger.register()
    assert (await stranger.refresh(tokens["refresh_token"])).json()["error"] == "invalid_grant"
    assert (await knock.refresh(tokens["refresh_token"])).status_code == 200


async def test_a_token_is_only_for_twiggy(knock):
    """A server that is not ours says that we sign its users in. It must not get a token that opens Twiggy."""
    assert (await knock.authorize(resource="https://evil.example/mcp"))["error"] == "invalid_target"


async def test_a_refresh_token_works_once(app, new_person, knock):
    first = (await knock.swap(await knock.allowed_by(await new_person()))).json()
    assert not await works(app, first["refresh_token"]), "it opens nothing by itself"
    second = (await knock.refresh(first["refresh_token"])).json()
    assert await works(app, second["access_token"])
    assert (await knock.refresh(first["refresh_token"])).json()["error"] == "invalid_grant"


async def test_disconnecting_works_at_once(app, new_person, knock):
    someone = await new_person()
    tokens = (await knock.swap(await knock.allowed_by(someone))).json()
    web = await someone.in_the_app()
    (connection,) = (await web.get("/api/connections")).json()["connections"]
    tokens = (await knock.refresh(tokens["refresh_token"])).json()  # after the page was loaded
    await web.delete(f"/api/connections/{connection['id']}")
    assert not await works(app, tokens["access_token"])
    assert (await knock.refresh(tokens["refresh_token"])).json()["error"] == "invalid_grant"


async def test_signing_in_again_replaces_the_old_connection(new_person, knock):
    someone = await new_person()
    for _ in range(2):
        await knock.swap(await knock.allowed_by(someone))
    assert len((await (await someone.in_the_app()).get("/api/connections")).json()["connections"]) == 1


async def test_only_a_logged_in_person_can_allow_it_and_only_once(app, new_person, knock):
    question = f"/api/oauth/requests/{(await knock.authorize())['request']}"
    someone = await new_person()
    assert (await browser(app).post(question, json={"allow": True})).status_code == 401
    assert (await someone.web.post(question, json={"allow": True})).status_code == 401, "nor another assistant"
    web = await someone.in_the_app()
    assert (await web.post(question, json={"allow": True})).status_code == 200
    assert (await web.post(question, json={"allow": True})).status_code == 404
    assert (await web.get("/api/oauth/requests/none")).status_code == 404


async def test_the_question_names_an_app_by_its_scheme(new_person, app):
    knock, address = Knock(app), "cursor://anysphere.cursor-mcp/oauth/callback"
    await knock.register(address, client_name="Cur\u202esor <b>")
    question = (await knock.authorize(redirect_uri=address))["request"]
    asked = await (await (await new_person()).in_the_app()).get(f"/api/oauth/requests/{question}")
    assert asked.json() == {"client_name": "Cur sor b", "redirect_host": "cursor:", "is_local": True}


async def test_nobody_can_fill_our_database_from_these_doors(app):
    assert (await Knock(app).web.post("/register", content=b"x" * 10_000)).status_code == 413
    knock = Knock(app)
    codes = {(await knock.web.get("/.well-known/oauth-authorization-server")).status_code for _ in range(301)}
    assert codes == {200, 429}
