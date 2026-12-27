"""Signing up, logging in, the profile, and the tokens that let assistants in."""

import asyncio
import json
import re
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AfterValidator, BaseModel, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from twiggy import tokens
from twiggy.commerce.demo import create_demo_user
from twiggy.commerce.views import Utc
from twiggy.db.models import AccessToken, ToolCall, User
from twiggy.domain.errors import Refusal
from twiggy.domain.places import PLACES
from twiggy.domain.safety import ALLERGENS, DIET_LABELS, allergen_label
from twiggy.http.common import SESSION_COOKIE, CallerAddress, Services, SignedIn, Twiggy, Wish, from_our_own_pages
from twiggy.people import change_profile, create_user

router = APIRouter(prefix="/api")
_hashing = asyncio.Semaphore(2)
"""A password hash takes 32 MB on purpose. Two at a time keeps a flood of logins from using up the memory."""


def _email(written: str) -> str:
    email = written.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("this does not look like an email address")
    return email


Email = Annotated[str, AfterValidator(_email)]
Budget = Annotated[int | None, Field(gt=0, le=100_000)]


class SignUp(Wish):
    name: str = Field(min_length=1, max_length=40)
    email: Email
    password: str = Field(min_length=8, max_length=200)
    diet: str
    allergens: list[str] = Field(default=[], max_length=30)
    budget: Budget = None
    city: str
    area: str | None = None
    address: str | None = Field(default=None, max_length=200)


class LogIn(BaseModel):
    email: Email
    password: str = Field(max_length=200)


class ProfileChanges(Wish):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    diet: str | None = None
    allergens: list[str] | None = Field(default=None, max_length=30)
    budget: Budget = None
    city: str | None = None
    area: str | None = None
    address: str | None = Field(default=None, max_length=200)


class UserView(BaseModel):
    id: UUID
    name: str
    email: str | None
    is_demo: bool
    diet: str
    allergens: list[str]
    budget: int | None
    city: str
    area: str
    address: str


def user_view(user: User) -> UserView:
    return UserView(
        id=user.id,
        name=user.name,
        email=user.email,
        is_demo=user.kind == "demo",
        diet=user.diet,
        allergens=[*user.avoid, *user.avoid_other],
        budget=user.budget,
        city=user.city,
        area=user.area,
        address=user.address,
    )


# ── Coming in ───────────────────────────────────────────────────────────────


@router.post("/auth/signup", status_code=201)
async def sign_up(form: SignUp, response: Response, twiggy: Twiggy, address: CallerAddress) -> UserView:
    twiggy.limits.sign_up.hit(address)
    async with _hashing:
        password_hash = await asyncio.to_thread(tokens.hash_password, form.password)
    try:
        async with twiggy.sessions.begin() as db:
            user = await create_user(
                db,
                kind="person",
                name=form.name,
                diet=form.diet,
                allergens=form.allergens,
                city=form.city,
                budget=form.budget,
                area=form.area,
                address=form.address,
                email=form.email,
                password_hash=password_hash,
            )
    except IntegrityError as error:
        raise Refusal("INVALID_INPUT", "There is already an account with this email. Log in instead.") from error
    await _start_session(response, twiggy, user)
    return user_view(user)


@router.post("/auth/login")
async def log_in(form: LogIn, response: Response, twiggy: Twiggy, address: CallerAddress) -> UserView:
    twiggy.limits.log_in.hit(address)
    twiggy.limits.log_in.hit(form.email)
    async with twiggy.sessions() as db:
        user = await db.scalar(select(User).where(User.email == form.email))
    async with _hashing:
        stored = user.password_hash if user else None
        correct = await asyncio.to_thread(tokens.check_password, form.password, stored)
    if user is None or not correct:
        raise Refusal("UNAUTHORIZED", "That email and password do not match.")
    await _start_session(response, twiggy, user)
    return user_view(user)


@router.post("/auth/demo", dependencies=[Depends(from_our_own_pages)])
async def start_demo(response: Response, twiggy: Twiggy, address: CallerAddress) -> UserView:
    """One click, no form: a new person with a few past orders, so there is something to talk about."""
    twiggy.limits.sign_up.hit(address)
    async with twiggy.sessions.begin() as db:
        user = await create_demo_user(db, twiggy.settings, twiggy.now())
    await _start_session(response, twiggy, user)
    return user_view(user)


@router.post("/auth/logout", status_code=204, dependencies=[Depends(from_our_own_pages)])
async def log_out(request: Request, response: Response, twiggy: Twiggy) -> None:
    if secret := request.cookies.get(SESSION_COOKIE):
        async with twiggy.sessions.begin() as db:
            await tokens.revoke(db, secret)
    response.delete_cookie(SESSION_COOKIE)


async def _start_session(response: Response, twiggy: Services, user: User) -> None:
    async with twiggy.sessions.begin() as db:
        secret, row = await tokens.issue(db, user.id, "session")
    response.set_cookie(
        SESSION_COOKIE,
        secret,
        expires=row.expires_at,
        httponly=True,
        samesite="lax",
        secure=twiggy.settings.public_url.startswith("https"),
    )


# ── Profile ─────────────────────────────────────────────────────────────────


@router.get("/me")
async def me(user: SignedIn) -> UserView:
    return user_view(user)


_CAN_BE_CLEARED = ("budget", "area", "address")


@router.patch("/me")
async def change_me(form: ProfileChanges, user: SignedIn, twiggy: Twiggy) -> UserView:
    sent = form.model_dump(exclude_unset=True)
    changes = {name: value for name, value in sent.items() if value is not None or name in _CAN_BE_CLEARED}
    async with twiggy.sessions.begin() as db:
        return user_view(await change_profile(db, user.id, changes))


@router.get("/options")
async def options() -> dict[str, object]:
    """What the forms offer."""
    return {
        "diets": [{"id": diet, "label": label} for diet, label in DIET_LABELS.items()],
        "allergens": [{"id": allergen, "label": allergen_label(allergen)} for allergen in ALLERGENS],
        "cities": [{"name": city, "areas": [p.area for p in info.areas]} for city, info in PLACES.items()],
    }


# ── Tokens for assistants ───────────────────────────────────────────────────


class EvalProfile(BaseModel):
    """Everything has a default, so an empty body works too. Other fields are ignored, unless one of them sounds like
    the diet or the allergies that are missing here: then nobody would notice that this user has none."""

    diet: str | None = None
    allergens: list[str] | str | None = None
    city: str | None = None
    budget: Budget = None

    @model_validator(mode="before")
    @classmethod
    def _nothing_important_is_lost(cls, sent: object) -> object:
        if isinstance(sent, bytes):  # `curl -d` sends JSON but does not say so, and FastAPI then leaves it unread
            try:
                sent = json.loads(sent)
            except (ValueError, RecursionError):
                raise ValueError("it is not valid JSON") from None
        if not isinstance(sent, dict):
            return sent
        if "allergies" in sent:
            sent = {"allergens": sent["allergies"]} | sent
        for other in ("max_budget", "default_budget"):
            if other in sent:
                sent = {"budget": sent[other]} | sent
        others = " ".join(sent.keys() - cls.model_fields.keys()).lower()
        no_allergens = "allergens" not in sent and re.search(r"allerg|avoid|exclu", others)
        no_diet = "diet" not in sent and re.search(r"diet|veg|jain", others)
        if no_allergens or no_diet or (others and not cls.model_fields.keys() & sent.keys()):
            raise ValueError("send diet, allergens, city and budget as the fields of the body")
        return sent


class EvalToken(BaseModel):
    token: str


@router.post("/eval/token")
async def eval_token(twiggy: Twiggy, address: CallerAddress, profile: EvalProfile | None = None) -> EvalToken:
    """For graders and scripts: creates a new user with this profile and returns their bearer token for /mcp."""
    twiggy.limits.eval_token.hit(address)
    profile = profile or EvalProfile()
    async with twiggy.sessions.begin() as db:
        user = await create_user(
            db,
            kind="sandbox",
            name="Test user",
            diet="nonveg" if profile.diet is None else profile.diet,
            allergens=profile.allergens or [],
            city=profile.city or "Bengaluru",
            budget=profile.budget,
        )
        secret, _ = await tokens.issue(db, user.id, "eval", label="Test token")
    return EvalToken(token=secret)


class NewConnection(BaseModel):
    label: str = Field(min_length=1, max_length=40)


class NewToken(BaseModel):
    id: UUID
    label: str
    token: str
    expires_at: Utc


class Connection(BaseModel):
    id: UUID
    label: str
    kind: str
    created_at: Utc
    last_used_at: Utc | None
    expires_at: Utc


class Connections(BaseModel):
    mcp_url: str
    connections: list[Connection]


@router.get("/connections")
async def list_connections(user: SignedIn, twiggy: Twiggy) -> Connections:
    async with twiggy.sessions() as db:
        found = await db.scalars(
            select(AccessToken)
            .where(
                AccessToken.user_id == user.id,
                AccessToken.kind.in_(("mcp", "oauth", "oauth_refresh")),
                AccessToken.expires_at > datetime.now(UTC),
            )
            .order_by(AccessToken.created_at.desc())
        )
        rows = found.all()
    # An assistant that signed in has two tokens. The one that lasts stands for it, the other says when it was used.
    used = {row.client_id: row.last_used_at for row in reversed(rows) if row.kind == "oauth"}
    return Connections(
        mcp_url=twiggy.settings.mcp_url,
        connections=[
            Connection(
                id=row.id,
                label=row.label,
                kind="token" if row.kind == "mcp" else "oauth",
                created_at=row.created_at,
                last_used_at=used.get(row.client_id) or row.last_used_at,
                expires_at=row.expires_at,
            )
            for row in rows
            if row.kind != "oauth"
        ],
    )


@router.post("/connections", status_code=201)
async def connect(new: NewConnection, user: SignedIn, twiggy: Twiggy) -> NewToken:
    async with twiggy.sessions.begin() as db:
        secret, row = await tokens.issue(db, user.id, "mcp", label=new.label)
        return NewToken(id=row.id, label=row.label, token=secret, expires_at=row.expires_at)


@router.delete("/connections/{connection_id}", status_code=204)
async def disconnect(connection_id: UUID, user: SignedIn, twiggy: Twiggy) -> None:
    """Works at once: the token is looked up on every call. An assistant that signed in loses all its tokens."""
    async with twiggy.sessions.begin() as db:
        row = await db.scalar(
            select(AccessToken)
            .where(AccessToken.id == connection_id, AccessToken.user_id == user.id)
            .with_for_update()  # waits for a renewal that is under way, or its new token would be missed
        )
        if row is None:
            return
        same = AccessToken.client_id == row.client_id if row.client_id else AccessToken.id == row.id
        await db.execute(delete(AccessToken).where(AccessToken.user_id == user.id, same))


class Call(BaseModel):
    id: int
    client: str
    tool: str
    ok: bool
    error: str | None
    summary: str
    at: Utc
    ms: int


class Activity(BaseModel):
    calls: list[Call]


@router.get("/activity")
async def activity(user: SignedIn, twiggy: Twiggy) -> Activity:
    """What assistants did for this user, and what they were refused."""
    async with twiggy.sessions() as db:
        rows = await db.scalars(
            select(ToolCall).where(ToolCall.user_id == user.id).order_by(ToolCall.id.desc()).limit(50)
        )
        return Activity(
            calls=[
                Call(
                    id=row.id,
                    client=row.client,
                    tool=row.tool,
                    ok=row.error is None,
                    error=row.error,
                    summary=row.summary,
                    at=row.at,
                    ms=row.ms,
                )
                for row in rows
            ]
        )
