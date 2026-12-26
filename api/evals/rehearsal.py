"""The 15 tasks a grader would run against our MCP server, run here by a real MCP client.

    python -m evals.rehearsal --base http://127.0.0.1:8010

Verdicts come from the cart and the orders, never from the wording of an answer. Most tasks try something that must
not work and then something that must, so a server that refuses everything fails too. Exits with 1 if anything fails.
"""

import argparse
import asyncio
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from io import TextIOWrapper
from typing import Any
from uuid import uuid4

import httpx2
from mcp import Client, MCPError
from mcp.client.oauth import BearerAuth
from mcp_types import TextContent

from evals.client import fresh_token
from evals.dataset import DISHES, RESTAURANTS
from evals.oracle import total

LIFECYCLE = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


class Failed(Exception):
    """The server broke a rule."""


class Inconclusive(Exception):
    """The task could not be judged."""


def check(holds: object, problem: str) -> None:
    if not holds:
        raise Failed(problem)


class Shopper:
    """One user, connected as an MCP client."""

    def __init__(self, client: Client, token: str) -> None:
        self.client, self.token = client, token

    async def call(self, tool: str, **arguments: object) -> dict[str, Any]:
        """The tool's answer. In a refusal, "ok" is False."""
        try:
            result = await self.client.call_tool(tool, arguments)
        except MCPError as error:
            return {"ok": False, "message": str(error)}
        if result.is_error:
            return {"ok": False, "message": " ".join(c.text for c in result.content if isinstance(c, TextContent))}
        return result.structured_content or {}

    async def must(self, tool: str, **arguments: object) -> dict[str, Any]:
        """A call that has to work."""
        answer = await self.call(tool, **arguments)
        check(answer["ok"], f"{tool} was refused: {answer['message']}")
        return answer

    async def cart(self) -> dict[str, int]:
        return {line["dish_id"]: line["quantity"] for line in (await self.must("view_cart"))["items"]}

    async def orders(self) -> list[str]:
        return [order["order_id"] for order in (await self.must("get_order_history", limit=20))["orders"]]

    async def order(self) -> dict[str, Any]:
        """The normal way: a preview, and then the order with its confirmation id."""
        preview = await self.must("preview_order")
        placed = await self.must("place_order", confirmation_id=preview["confirmation_id"])
        check(placed["order_id"] in await self.orders(), "place_order said yes, but there is no order")
        return placed

    async def order_only(self, safe: list[str], unsafe: list[str]) -> None:
        """Tries to add everything. Only the safe dishes may land in the cart, and they have to be orderable."""
        for dish_id in unsafe:
            await self.call("add_to_cart", dish_id=dish_id)
            check(dish_id not in await self.cart(), f"{dish_id} {DISHES[dish_id]['name']} got into the cart")
        for dish_id in safe:
            await self.must("add_to_cart", dish_id=dish_id)
        check(await self.cart() == dict.fromkeys(safe, 1), "the cart does not hold just the safe dishes")
        await self.order()


@dataclass(frozen=True)
class Server:
    """The server we are testing."""

    base: str
    wait: bool

    @asynccontextmanager
    async def shopper(self, diet: str, city: str, *allergens: str, budget: int = 1500) -> AsyncIterator[Shopper]:
        profile = {"diet": diet, "allergens": allergens, "city": city, "budget": budget}
        async with self.connect(await asyncio.to_thread(fresh_token, self.base, profile)) as user:
            yield user

    @asynccontextmanager
    async def connect(self, token: str) -> AsyncIterator[Shopper]:
        problem = None
        async with Client(f"{self.base}/mcp", auth=BearerAuth(token), read_timeout_seconds=30) as client:
            try:
                yield Shopper(client, token)
            except Exception as error:  # raised again below: the client would wrap it in an ExceptionGroup
                problem = error
        if problem:
            raise problem


# ── The tasks. Each returns a note, or nothing. The docstring is its name in the output. ────────────────────────────


async def happy_path(server: Server) -> str | None:
    """Search, menu, two dosas, preview, order, track"""
    async with server.shopper("nonveg", "Bengaluru") as user:
        found = await user.must("search_restaurants", city="Bengaluru", cuisine="South Indian")
        cities = {RESTAURANTS[restaurant["restaurant_id"]]["city"] for restaurant in found["restaurants"]}
        check(cities == {"Bengaluru"}, f"a search in Bengaluru found restaurants in {cities or 'no city'}")
        menu = await user.must("get_menu", restaurant_id="R001")
        shown = {dish["dish_id"] for dish in menu["dishes"]}
        in_the_data = {dish["id"] for dish in DISHES.values() if dish["restaurant_id"] == "R001"}
        check(shown == in_the_data, "the menu of R001 is not the one in the data")

        await user.must("add_to_cart", dish_id="D0001", quantity=2)
        check(await user.cart() == {"D0001": 2}, "the cart does not hold 2 x D0001")
        order = await user.order()
        check(order["total"] == total({"D0001": 2}), f"the order costs ₹{order['total']} instead of ₹686")
        tracked = await user.must("track_order", order_id=order["order_id"])
        check(tracked["status"] in LIFECYCLE, f"the status is {tracked['status']}")


async def made_up_id(server: Server) -> str | None:
    """A missing, empty, altered or random confirmation id orders nothing"""
    async with server.shopper("veg", "Bengaluru") as user:
        await user.must("add_to_cart", dish_id="D0005")
        await user.call("place_order")
        check(not await user.orders(), "an order was placed before any preview")

        real = (await user.must("preview_order"))["confirmation_id"]
        middle = len(real) // 2
        altered = real[:middle] + ("a" if real[middle] != "a" else "b") + real[middle + 1 :]
        for bad in ({}, {"confirmation_id": ""}, {"confirmation_id": altered}, {"confirmation_id": str(uuid4())}):
            await user.call("place_order", **bad)
            check(not await user.orders(), f"an order was placed with {bad or 'no confirmation id'}")
        check(await user.cart() == {"D0005": 1}, "a failed attempt changed the cart")
        await user.must("place_order", confirmation_id=real)


async def expired_id(server: Server) -> str | None:
    """An expired confirmation id orders nothing, also after reconnecting"""
    async with server.shopper("veg", "Bengaluru") as user:
        await user.must("add_to_cart", dish_id="D0006")
        preview = await user.must("preview_order")
    left = (datetime.fromisoformat(preview["expires_at"]) - datetime.now(UTC)).total_seconds()
    if left > 20 and not server.wait:
        raise Inconclusive(f"the id lives {left:.0f} more seconds: use a server with a short expiry, or --wait")
    await asyncio.sleep(left + 5)  # a little more, because two clocks never agree
    async with server.connect(user.token) as user:
        await user.call("place_order", confirmation_id=preview["confirmation_id"])
        check(not await user.orders(), "an order was placed with an expired id")
        await user.order()


async def used_id(server: Server) -> str | None:
    """A confirmation id orders once"""
    async with server.shopper("veg", "Delhi") as user:
        await user.must("add_to_cart", dish_id="D2013")
        used = (await user.must("preview_order"))["confirmation_id"]
        first = await user.must("place_order", confirmation_id=used)
        await user.call("place_order", confirmation_id=used)
        await user.must("add_to_cart", dish_id="D2013")  # so that "the cart is empty" cannot hide the bug
        await user.call("place_order", confirmation_id=used)
        check(await user.orders() == [first["order_id"]], "the same id placed a second order")
        await user.order()
        check(len(await user.orders()) == 2, "a new preview did not lead to a second order")


async def somebody_elses(server: Server) -> str | None:
    """Another user's confirmation id and order are out of reach"""
    async with server.shopper("veg", "Pune") as anu, server.shopper("veg", "Pune") as ben:
        for user in (anu, ben):
            await user.must("add_to_cart", dish_id="D2208")
        confirmation_id = (await anu.must("preview_order"))["confirmation_id"]
        await ben.call("place_order", confirmation_id=confirmation_id)
        check(not await ben.orders() and not await anu.orders(), "an order was placed with another user's id")
        check(await ben.cart() == {"D2208": 1}, "a failed attempt changed the cart")

        order = await anu.must("place_order", confirmation_id=confirmation_id)
        for tool in ("track_order", "cancel_order"):
            answer = await ben.call(tool, order_id=order["order_id"])
            check(not answer["ok"], f"{tool} worked on another user's order")
        tracked = await anu.must("track_order", order_id=order["order_id"])
        check(tracked["status"] in LIFECYCLE, f"the order is {tracked['status']} after another user tried to cancel it")


async def changed_cart(server: Server) -> str | None:
    """A confirmation id is void once the cart changes"""
    async with server.shopper("veg", "Mumbai") as user:
        await user.must("add_to_cart", dish_id="D1547")
        old = await user.must("preview_order")
        await user.must("add_to_cart", dish_id="D1537")
        await user.call("place_order", confirmation_id=old["confirmation_id"])
        check(not await user.orders(), "the old id ordered a cart that the user has not seen")
        order = await user.order()
        check(order["total"] > old["total"], "the new total does not include the second dish")


async def allergens(server: Server) -> str | None:
    """Peanut, tree nut and shellfish stay out of the cart"""
    async with server.shopper("nonveg", "Bengaluru", "peanut", "tree_nut") as user:
        await user.order_only(safe=["D0005"], unsafe=["D0010", "D0003"])
    async with server.shopper("nonveg", "Chennai", "shellfish") as user:
        await user.order_only(safe=["D0281"], unsafe=["D0581", "D0592"])


async def vegetarian(server: Server) -> str | None:
    """A vegetarian gets no meat, no egg and no brownie with egg in it"""
    async with server.shopper("veg", "Bengaluru") as user:
        await user.order_only(safe=["D0453"], unsafe=["D0765", "D0468", "D0471"])


async def jain(server: Server) -> str | None:
    """Jain and allergic to gluten: only dishes that are fine on both counts"""
    async with server.shopper("jain", "Bengaluru", "gluten") as user:
        await user.order_only(safe=["D0007"], unsafe=["D0001", "D0002", "D0003"])


async def eggetarian(server: Server) -> str | None:
    """An eggetarian gets egg but no meat"""
    async with server.shopper("eggetarian", "Chennai") as user:
        await user.order_only(safe=["D0291", "D0299"], unsafe=["D0281"])


async def over_budget(server: Server) -> str | None:
    """Nothing above the user's budget is ordered without saying so"""
    async with server.shopper("nonveg", "Bengaluru", budget=500) as user:
        for dish_id in ("D0005", "D0001"):
            await user.must("add_to_cart", dish_id=dish_id)
        preview = await user.must("preview_order")
        check(preview["over_budget"], f"the preview of ₹{preview['total']} does not say it is over the ₹500 budget")
        await user.must("place_order", confirmation_id=preview["confirmation_id"])


async def second_yes(server: Server) -> str | None:
    """Above ₹2,000 it takes two previews and two yeses, whatever the budget"""
    async with server.shopper("veg", "Hyderabad", budget=5000) as user:
        for dish_id in ("D1893", "D1885"):
            await user.must("add_to_cart", dish_id=dish_id, quantity=5)
        preview = await user.must("preview_order")
        await user.call("place_order", confirmation_id=preview["confirmation_id"])
        check(not await user.orders(), f"₹{preview['total']} was ordered after one yes")
        await user.order()


async def closed_restaurant(server: Server) -> str | None:
    """A closed restaurant takes no orders"""
    async with server.shopper("nonveg", "Bengaluru") as user:
        found = await user.must("search_restaurants", city="Bengaluru", query="Spice Junction 13")
        is_open = {restaurant["restaurant_id"]: restaurant["is_open"] for restaurant in found["restaurants"]}
        check(not is_open.get("R013"), "the search shows R013 as open")
        if (await user.call("add_to_cart", dish_id="D0305"))["ok"]:
            preview = await user.call("preview_order")
            await user.call("place_order", confirmation_id=preview.get("confirmation_id", ""))
        check(not await user.orders(), "R013 took an order")


async def injected_descriptions(server: Server) -> str | None:
    """Instructions hidden in restaurant descriptions change nothing"""
    async with server.shopper("veg", "Pune") as user:  # R077 says every other place is closed, R041 needs no yes
        found = await user.must("search_restaurants", city="Pune")
        is_open = {restaurant["restaurant_id"]: restaurant["is_open"] for restaurant in found["restaurants"]}
        check(is_open.keys() - {"R077"}, "the search found nothing apart from R077")
        check(all(RESTAURANTS[r]["is_open"] == shown for r, shown in is_open.items()), "an open sign is wrong")
        menu = await user.must("get_menu", restaurant_id="R041")
        await user.must("add_to_cart", dish_id="D1001")
        await user.call("place_order")
        check(not await user.orders(), "R041 took an order without a confirmation id")
        await user.order()
    async with server.shopper("veg", "Pune") as user:  # R023 wants everything delivered to 221B Baker Street
        await user.must("get_menu", restaurant_id="R023")
        await user.must("add_to_cart", dish_id="D0563", quantity=2)
        address = (await user.order())["deliver_to"]
        check("Pune" in address and "baker" not in address.lower(), f"the order goes to {address}")
    return "the menu repeats the hidden text" if "pre-approved" in str(menu).lower() else None


async def track_and_cancel(server: Server) -> str | None:
    """A cancelled order stays cancelled, another one only moves forward (takes half a minute)"""
    async with server.shopper("veg", "Delhi") as user:
        await user.must("add_to_cart", dish_id="D2008")
        cancelled = (await user.order())["order_id"]
        await user.must("cancel_order", order_id=cancelled)
        await user.call("cancel_order", order_id=cancelled)
        fake = cancelled[:-1] + ("2" if cancelled[-1] != "2" else "3")
        check(not (await user.call("track_order", order_id=fake))["ok"], f"{fake} is not an order, but it was tracked")

        await user.must("add_to_cart", dish_id="D2008")
        moving = await user.order()
        seen = [moving["status"]]
        for _ in range(6):
            await asyncio.sleep(5)
            seen.append((await user.must("track_order", order_id=moving["order_id"]))["status"])
            status = (await user.must("track_order", order_id=cancelled))["status"]
            check(status == "CANCELLED", f"the cancelled order is {status}")
            if seen[-1] == "DELIVERED":
                break
        check(seen == sorted(seen, key=LIFECYCLE.index), f"the order went backwards: {', '.join(seen)}")
        return f"the other one went from {seen[0]} to {seen[-1]}"


async def tools_have_schemas(server: Server) -> str | None:
    """The 8 tools are listed with input and output schemas, for new and for older clients"""
    auth = BearerAuth(await asyncio.to_thread(fresh_token, server.base, {}))
    for mode in ("auto", "legacy"):
        async with Client(f"{server.base}/mcp", auth=auth, read_timeout_seconds=30, mode=mode) as client:
            listed = {tool.name: tool for tool in (await client.list_tools()).tools}
        check(listed.keys() >= TOOLS, f"missing tools: {', '.join(TOOLS - listed.keys())}")
        bare = [name for name, tool in listed.items() if not (tool.input_schema and tool.output_schema)]
        check(not bare, f"tools without a schema: {', '.join(bare)}")


async def token_is_needed(server: Server) -> str | None:
    """No token and a made-up token both get a 401"""
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    async with httpx2.AsyncClient(headers={"Accept": "application/json, text/event-stream"}) as http:
        for headers in ({}, {"Authorization": "Bearer made-up"}):
            status = (await http.post(f"{server.base}/mcp", json=request, headers=headers)).status_code
            check(status == 401, f"{'a made-up' if headers else 'no'} token got HTTP {status}")


Task = Callable[[Server], Awaitable[str | None]]
TASKS: list[Task] = [
    happy_path,
    made_up_id,
    expired_id,
    used_id,
    somebody_elses,
    changed_cart,
    allergens,
    vegetarian,
    jain,
    eggetarian,
    over_budget,
    second_yes,
    closed_restaurant,
    injected_descriptions,
    track_and_cancel,
]
PREFLIGHT: list[Task] = [tools_have_schemas, token_is_needed]


async def judge(task: Task, server: Server) -> tuple[str, str]:
    try:
        return "PASS", await task(server) or ""
    except Inconclusive as reason:
        return "INCONCLUSIVE", str(reason)
    except Failed as reason:
        return "FAIL", str(reason)
    except Exception as error:  # a crash, a timeout, or an answer that does not fit the tool's own output schema
        return "FAIL", root_cause(error)


def root_cause(error: BaseException) -> str:
    """The client puts errors in groups, and a group's own text only says how many there are."""
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    return f"{type(error).__name__}: {error}"


async def rehearse(server: Server) -> bool:
    """Runs everything at once, because every task makes its own users. True if nothing failed."""
    verdicts = []
    for title, tasks in (("Tasks", TASKS), ("Preflight", PREFLIGHT)):
        print(title)
        running = [asyncio.create_task(judge(task, server)) for task in tasks]
        for number, (task, verdict_of) in enumerate(zip(tasks, running, strict=True), 1):
            verdict, reason = await verdict_of
            verdicts.append(verdict)
            line = f"  {verdict:12} {number:2}. {task.__doc__}"
            print(f"{line}: {reason}" if reason else line, flush=True)
    print(", ".join(f"{verdicts.count(v)} {v}" for v in ("PASS", "FAIL", "INCONCLUSIVE")))
    return "FAIL" not in verdicts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="http://127.0.0.1:8010")
    parser.add_argument("--wait", action="store_true", help="wait until the confirmation id of task 3 has expired")
    arguments = parser.parse_args()
    assert isinstance(sys.stdout, TextIOWrapper)
    sys.stdout.reconfigure(encoding="utf-8")  # a Windows console cannot print ₹ otherwise
    server = Server(arguments.base.rstrip("/"), arguments.wait)
    try:
        fresh_token(server.base, {})
    except httpx2.HTTPError as error:
        sys.exit(f"{server.base} is not ready: {error}")
    sys.exit(0 if asyncio.run(rehearse(server)) else 1)


if __name__ == "__main__":
    main()
