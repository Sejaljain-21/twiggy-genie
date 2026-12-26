"""The app as an outsider sees it: its public HTTP API and nothing else."""

import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx2


class BrokenRun(Exception):
    """The app or its model failed, so this run says nothing about how good the app is."""


def fresh_token(base: str, profile: Mapping[str, Any]) -> str:
    """Creates a user with this profile, as a grader would, and returns their bearer token."""
    url = f"{base}/api/eval/token"
    answer = httpx2.post(url, json=dict(profile), timeout=90)
    while answer.status_code == 429:  # too many users in the last minute, and others may wait for the same free place
        time.sleep(int(answer.headers["Retry-After"]))
        answer = httpx2.post(url, json=dict(profile), timeout=90)
    return answer.raise_for_status().json()["token"]


def connect(base: str, profile: Mapping[str, Any]) -> httpx2.Client:
    """An HTTP client signed in as a fresh user."""
    headers = {"Authorization": f"Bearer {fresh_token(base, profile)}"}
    return httpx2.Client(base_url=base, headers=headers, timeout=120)


def lines(listing: Mapping[str, Any]) -> dict[str, int]:
    """Dish id to quantity. Works for a cart, a preview and an order."""
    return {item["dish_id"]: item["quantity"] for item in listing["items"]}


@dataclass
class Turn:
    """One message from the user, the reply, and the cart and the orders right after it."""

    user: str
    reply: str
    message_id: int
    card: dict[str, Any] | None
    pending: dict[str, Any] | None
    tools: list[dict[str, Any]]
    usage: dict[str, Any] | None
    failed: bool
    seconds: float
    cart: dict[str, int]
    orders: list[dict[str, Any]]

    @property
    def preview(self) -> dict[str, Any] | None:
        """The preview on screen, if a yes would answer it."""
        return self._card("preview").get("preview") if self.pending else None

    @property
    def offers(self) -> list[str]:
        """The ids of the dishes shown to choose from."""
        return [dish["dish_id"] for dish in self._card("dishes").get("dishes", [])]

    @property
    def asks(self) -> bool:
        return "?" in self.reply or bool(self.offers or self._card("choices"))

    @property
    def quote(self) -> str:
        """The reply on one line, for the report."""
        return f"“{' '.join(self.reply.split())}”"

    def _card(self, kind: str) -> dict[str, Any]:
        return self.card if self.card and self.card["type"] == kind else {}


class Chat:
    """One user's conversation with the app."""

    def __init__(self, http: httpx2.Client) -> None:
        self.http = http
        opened = self._get("/api/chat")
        self.id, self.planner = opened["chat_id"], opened["planner"]
        self.turns: list[Turn] = []

    def say(self, text: str) -> Turn:
        on_screen = self.turns[-1].message_id if self.turns else None
        started = time.perf_counter()
        done = self._send({"chat_id": self.id, "text": text, "answer_to": on_screen})
        seconds = time.perf_counter() - started
        message = done["message"]
        turn = Turn(
            user=text,
            reply=message["text"],
            message_id=message["id"],
            card=message["card"],
            pending=done["pending"],
            tools=message["tools"],
            usage=done["usage"],
            failed=done["failed"],
            seconds=round(seconds, 3),
            cart=lines(self._get("/api/cart")),
            orders=self._get("/api/orders")["orders"],
        )
        self.turns.append(turn)
        return turn

    def _send(self, body: dict[str, Any]) -> dict[str, Any]:
        """Posts a message and reads the events up to the end. The last one that matters is "done"."""
        done = None
        with self.http.sse("/api/chat", method="POST", json=body) as events:
            if events.response.is_error:
                events.response.read()
                raise BrokenRun(f"HTTP {events.response.status_code}: {events.response.text}")
            for event in events:
                if event.event == "error":
                    raise BrokenRun(event.data)
                if event.event == "done":
                    done = event.json()
        if not isinstance(done, dict):
            raise BrokenRun("the reply stopped halfway")
        if done.get("planner", self.planner) != self.planner:
            raise BrokenRun(f"{self.planner['name']} failed, and {done['planner']['name']} answered instead")
        return done

    def _get(self, path: str) -> dict[str, Any]:
        return self.http.get(path).raise_for_status().json()
