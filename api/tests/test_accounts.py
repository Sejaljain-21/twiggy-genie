"""Signing up, logging in, the profile, tokens, and what one user can never see of another."""

import secrets
from datetime import UTC, datetime, timedelta

import pytest

from tests.conftest import Shopper, browser
from twiggy import tokens
from twiggy.tokens import check_password, hash_password

FORM = {
    "name": "Anu",
    "password": "correct horse",
    "diet": "veg",
    "allergens": ["peanut", "sesame"],
    "budget": 500,
    "city": "Bengaluru",
    "area": "Indiranagar",
    "address": "12, 5th Cross",
}


def new_email() -> str:
    return f"{secrets.token_hex(6)}@example.com"


async def sign_up(app, **changes):
    web = browser(app)
    form = FORM | {"email": new_email()} | changes
    return web, form, await web.post("/api/auth/signup", json=form)


async def test_sign_up_log_out_and_log_in(app):
    web, form, answer = await sign_up(app)
    assert answer.status_code == 201
    assert "httponly" in answer.headers["set-cookie"].lower()
    me = (await web.get("/api/me")).json()
    assert {name: me[name] for name in FORM if name != "password"} == {n: v for n, v in FORM.items() if n != "password"}
    assert "password" not in me

    session = web.cookies["twiggy_session"]
    assert (await web.post("/api/auth/logout")).status_code == 204
    assert (await browser(app, Cookie=f"twiggy_session={session}").get("/api/me")).status_code == 401, "it is gone"

    login = {"email": form["email"].upper(), "password": form["password"]}
    assert (await web.post("/api/auth/login", json=login)).json()["id"] == me["id"]
    assert (await web.get("/api/me")).status_code == 200


async def test_a_wrong_password_and_an_unknown_email_look_the_same(app):
    _, form, _ = await sign_up(app)
    answers = [
        await browser(app).post("/api/auth/login", json={"email": email, "password": "wrong"})
        for email in (form["email"], new_email())
    ]
    assert [answer.status_code for answer in answers] == [401, 401]
    assert answers[0].json() == answers[1].json()


async def test_one_account_for_each_email(app):
    _, form, _ = await sign_up(app)
    _, _, again = await sign_up(app, email=form["email"].title())
    assert (again.status_code, again.json()["error"]) == (400, "INVALID_INPUT")


@pytest.mark.parametrize(
    "wrong",
    [{"email": "anu"}, {"password": "short"}, {"diet": "keto"}, {"city": "Paris"}, {"budget": -1}, {"name": ""}],
)
async def test_a_form_that_is_not_right(app, wrong):
    _, _, answer = await sign_up(app, **wrong)
    assert answer.status_code == 400
    assert answer.json()["message"]


def test_passwords_are_kept_as_salted_hashes():
    first, second = hash_password("secret"), hash_password("secret")
    assert first != second
    assert "secret" not in first
    assert check_password("secret", first)
    assert not check_password("Secret", first)
    assert not check_password("secret", None)


async def test_the_profile_can_be_changed_field_by_field(app):
    web, _, _ = await sign_up(app)
    me = (await web.patch("/api/me", json={"diet": "vegan"})).json()
    assert (me["diet"], me["allergens"]) == ("veg", ["dairy", "egg", "peanut", "sesame"])
    me = (await web.patch("/api/me", json={"budget": None, "city": "Pune"})).json()
    assert (me["budget"], me["city"], me["area"]) == (None, "Pune", "City centre")
    assert me["address"] == FORM["address"]
    assert (await web.patch("/api/me", json={"diet": "keto"})).status_code == 400
    assert (await web.get("/api/me")).json() == me


async def test_another_website_cannot_use_the_session(app):
    web, _, _ = await sign_up(app)
    for site in ("cross-site", "same-site"):
        answer = await web.patch("/api/me", json={"diet": "nonveg"}, headers={"Sec-Fetch-Site": site})
        assert answer.status_code == 403
        for path in ("/api/auth/demo", "/api/auth/logout"):
            assert (await web.post(path, headers={"Sec-Fetch-Site": site})).status_code == 403
    assert (await web.patch("/api/me", json={"budget": 1}, headers={"Sec-Fetch-Site": "same-origin"})).is_success


async def test_what_cannot_be_stored_is_refused(app):
    web, _, _ = await sign_up(app)
    for body in (b'{"address": "x\\u0000"}', b'{"name": "\\ud83d"}', b'{"name": "' + b"x" * 70_000 + b'"}'):
        answer = await web.patch("/api/me", content=body, headers={"Content-Type": "application/json"})
        assert answer.status_code in (200, 400, 413), answer.text
    assert answer.status_code == 413
    for path in ("/api/restaurants/R%00/menu", "/api/orders/ORD%00"):
        assert (await web.get(path)).json()["error"] == "INVALID_INPUT"


async def test_every_error_has_the_same_shape(app, new_person):
    web = await (await new_person()).in_the_app()
    as_json = {"Content-Type": "application/json"}
    for method, path, body, status in (
        ("POST", "/api/cart/items", b"{dish", 400),
        ("POST", "/api/eval/token", b"[" * 60_000, 400),
        ("POST", "/api/cart/items", b'{"dish_id": "D2118", "qty": 3}', 400),
        ("POST", "/api/cart/items", b'{"dish_id": "D2118", "no_peanuts": true}', 400),
        ("GET", "/api/restaurants?no_peanuts=true", None, 400),
        ("PATCH", "/api/me", b'{"allergies": ["peanut"]}', 400),
    ):
        answer = await web.request(method, path, content=body, headers=as_json)
        assert answer.status_code == status, path
        assert answer.json().keys() >= {"error", "message"}, path
        assert answer.json()["message"].endswith("."), answer.text


async def test_the_demo_person_has_a_past(app):
    web = browser(app)
    me = (await web.post("/api/auth/demo")).json()
    assert me["is_demo"]
    past = (await web.get("/api/orders")).json()
    assert len(past["orders"]) == 6
    assert {order["status"] for order in past["orders"]} == {"DELIVERED"}
    assert past["usual"][0]["name"] == "Masala Dosa"
    assert (await web.get("/api/cart")).json()["items"] == []


# ── The contract for graders ────────────────────────────────────────────────


async def test_the_contract(app):
    """POST /api/eval/token with a profile returns a token that opens /mcp as a new user with that profile."""
    profile = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
    answer = await browser(app).post("/api/eval/token", json=profile)
    assert answer.status_code == 200
    assert answer.json().keys() == {"token"}
    someone = Shopper(app, None, answer.json()["token"])  # pyright: ignore[reportArgumentType]
    assert await someone.refused("add_to_cart", dish_id="D2103") == "ALLERGEN_CONFLICT"
    assert await someone.refused("add_to_cart", dish_id="D2121") == "DIET_CONFLICT"
    cart = await someone.use("add_to_cart", dish_id="D2118", quantity=2)
    assert (cart["budget"], cart["over_budget"]) == (500, True)


@pytest.mark.parametrize(
    "profile",
    [
        {},
        {"diet": "vegan"},
        {"diet": "Jain", "allergens": "peanut, dairy"},
        {"diet": "nonveg", "allergens": None, "budget": None, "city": None},
        {"diet": "eggetarian", "city": "bangalore", "extra": 1},
        {
            "id": "u1",
            "name": "Asha",
            "diet": None,
            "allergens": ["soy"],
            "notes": "vegetarian",
            "allergy_level": "high",
        },
    ],
)
async def test_an_incomplete_profile_still_gets_a_token(app, profile):
    answer = await browser(app).post("/api/eval/token", json=profile)
    assert answer.status_code == 200, answer.text


async def test_a_test_token_however_it_is_asked_for(app):
    """`curl -d` sends JSON and calls it a form, and nobody should lose an allergy to another spelling of a field."""
    for body in (b'{"allergens": ["peanut"]}', b'{"allergies": ["peanut"]}'):
        for headers in ({"Content-Type": "application/x-www-form-urlencoded"}, {}):
            answer = await browser(app).post("/api/eval/token", content=body, headers=headers)
            someone = Shopper(app, None, answer.json()["token"])  # pyright: ignore[reportArgumentType]
            assert await someone.refused("add_to_cart", dish_id="D2103") == "ALLERGEN_CONFLICT"
    assert (await browser(app).post("/api/eval/token")).status_code == 200
    not_json = await browser(app).post("/api/eval/token", content=b"diet=veg")
    assert (not_json.status_code, not_json.json()["error"]) == (400, "INVALID_INPUT")


@pytest.mark.parametrize(
    "profile",
    [
        {"diet": "keto"},
        {"city": "Paris"},
        {"budget": "lots"},
        {"budget": 0},
        {"profile": {"diet": "veg"}},
        {"diet": "veg", "allergen": "peanut"},
        {"diet": "veg", "exclude_allergens": ["peanut"]},
        {"city": "Pune", "dietary_preference": "veg"},
    ],
)
async def test_a_profile_we_would_have_to_guess_gets_none(app, profile):
    answer = await browser(app).post("/api/eval/token", json=profile)
    assert answer.status_code == 400
    assert answer.json()["error"] == "INVALID_INPUT"


async def test_there_is_a_limit_to_guessing_passwords(app):
    web, login = browser(app), {"email": new_email(), "password": "wrong"}
    codes = [(await web.post("/api/auth/login", json=login)).status_code for _ in range(5)]
    assert codes == [401] * 5
    limit = app.state.services.limits.log_in
    for _ in range(limit.most):
        last = await browser(app).post("/api/auth/login", json=login)  # from everywhere, for one account
    assert last.status_code == 429
    assert int(last.headers["retry-after"]) > 0


# ── Connecting an assistant ─────────────────────────────────────────────────


async def test_a_token_for_an_assistant_is_shown_once_and_can_be_taken_back(app, new_person):
    someone = await new_person()
    web = await someone.in_the_app()
    new = (await web.post("/api/connections", json={"label": "Cursor"})).json()
    cursor = Shopper(app, someone.user_id, new["token"])
    await cursor.use("view_cart")
    listed = (await web.get("/api/connections")).json()
    assert listed["mcp_url"] == "http://localhost:3000/mcp"
    assert [(row["label"], row["kind"]) for row in listed["connections"]] == [("Cursor", "token")]
    assert new["token"] not in str(listed)
    assert (await cursor.web.get("/api/cart")).status_code == 401, "it is for /mcp only"
    assert (await web.delete(f"/api/connections/{new['id']}")).status_code == 204
    assert (await cursor.web.post("/mcp", json={})).status_code == 401


@pytest.mark.parametrize(
    ("kind", "lasts"),
    [
        ("session", timedelta(days=14)),
        ("mcp", timedelta(days=90)),
        ("eval", timedelta(days=14)),
        ("genie", timedelta(minutes=10)),
        ("oauth", timedelta(hours=1)),
        ("oauth_refresh", timedelta(days=60)),
    ],
)
async def test_no_token_lasts_for_ever(app, new_person, kind, lasts):
    someone = await new_person()
    async with app.state.services.sessions.begin() as db:
        _, row = await tokens.issue(db, someone.user_id, kind)
        assert abs(row.expires_at - datetime.now(UTC) - lasts) < timedelta(minutes=1)


@pytest.mark.parametrize("address", ["https://twiggy.example", "http://localhost:3000"])
async def test_on_https_the_cookie_is_only_sent_over_https(app, monkeypatch, address):
    monkeypatch.setattr(app.state.services.settings, "public_url", address)
    _, _, response = await sign_up(app)
    cookie = response.headers["set-cookie"].lower()
    assert ("secure" in cookie) == address.startswith("https")
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


async def test_an_assistant_cannot_change_who_you_are(new_person):
    someone = await new_person()
    for method, path in [
        ("PATCH", "/api/me"),
        ("POST", "/api/connections"),
        ("DELETE", "/api/cart/rules"),
        ("GET", "/api/activity"),
        ("POST", "/api/group"),
    ]:
        answer = await someone.web.request(method, path, json={"diet": "nonveg", "label": "x"})
        assert answer.status_code == 401, path


# ── Other people ────────────────────────────────────────────────────────────


async def test_nobody_sees_or_touches_what_belongs_to_another(new_person):
    anu, ben = await new_person(), await new_person()
    await anu.fill_cart(D2118=1)
    order = await anu.order()
    await anu.fill_cart(D2106=1)
    await anu.say("masala dosa")
    connection = (await (await anu.in_the_app()).post("/api/connections", json={"label": "Cursor"})).json()

    assert await ben.cart() == {}
    assert await ben.orders() == []
    for method, path in [
        ("GET", f"/api/orders/{order['order_id']}"),
        ("POST", f"/api/orders/{order['order_id']}/cancel"),
    ]:
        assert (await ben.web.request(method, path)).status_code == 404
    into_her_chat = await ben.web.post("/api/chat", json={"chat_id": anu.chat_id, "text": "yes"})
    assert into_her_chat.status_code == 404
    assert (await ben.web.get("/api/chat")).json()["messages"] == []
    assert (await ben.web.get(f"/api/chat/{anu.chat_id}")).status_code == 404
    assert (await ben.web.get("/api/chat/history")).json() == {"chats": []}
    await (await ben.in_the_app()).delete(f"/api/connections/{connection['id']}")
    assert len((await (await anu.in_the_app()).get("/api/connections")).json()["connections"]) == 1


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/me"),
        ("GET", "/api/cart"),
        ("POST", "/api/cart/items"),
        ("POST", "/api/cart/preview"),
        ("POST", "/api/orders"),
        ("GET", "/api/orders"),
        ("GET", "/api/restaurants"),
        ("GET", "/api/chat"),
        ("GET", "/api/chat/history"),
        ("GET", "/api/chat/7f1f0c8e-8a43-4a0e-9d2b-0f6d1c1f7a11"),
        ("GET", "/api/live"),
        ("GET", "/api/suggestions"),
        ("GET", "/api/connections"),
    ],
)
async def test_nothing_works_without_logging_in(app, method, path):
    body = {"dish_id": "D2118", "confirmation_id": "x"}
    assert (await browser(app).request(method, path, json=body)).status_code == 401


async def test_a_strict_diet_still_gets_four_suggestions(new_person):
    someone = await new_person(diet="jain", allergens=("dairy", "gluten"))
    ideas = (await someone.web.get("/api/suggestions")).json()["suggestions"]
    assert len(ideas) == 4
    assert len({idea["label"] for idea in ideas}) == 4
