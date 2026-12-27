"""One message from the user, from reading it to the question at the end.

take() is the answer to "when does Genie ask, and when does it act?". It is an ordered list: the first line that fits
decides. Everything about money is above the planner in that list, so a language model never decides whether a message
was a yes to an order, never holds place_order or cancel_order, and cannot talk its way past the preview.
"""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, Protocol

from mcp_types import Tool
from pydantic import BaseModel

from twiggy.domain.consent import Heard, answer
from twiggy.domain.reading import Reading, read
from twiggy.domain.safety import DIET_LABELS, Diet, DishFacts, Eater, allergen_label, problems, strictest
from twiggy.domain.words import names_of, plain
from twiggy.genie import lines
from twiggy.genie.lines import Line
from twiggy.genie.memory import Edit, Memory, Offer, Question
from twiggy.genie.shop import Result, Shop
from twiggy.genie.trace import label
from twiggy.genie.views import Card, ChoicesCard, DishesCard, OrderCard, PlannerView, PreviewCard, ToolTrace, Usage

PLANNER_TOOLS = (
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "update_cart_item",
    "view_cart",
    "track_order",
    "get_order_history",
)
"""All a planner can reach. Previewing, placing and cancelling are done by the code in this file."""

Emit = Callable[[str, BaseModel], None]


class TextDelta(BaseModel):
    delta: str


@dataclass(frozen=True)
class Person:
    """Who is asking, as far as a planner needs to know."""

    diet: Diet
    avoid: list[str]
    budget: int | None
    city: str


class Planner(Protocol):
    """Decides what to look for and what to put in the cart: a language model, or our simple rules."""

    view: PlannerView

    async def act(self, turn: "Turn") -> None: ...


class Turn:
    def __init__(self, memory: Memory, person: Person, text: str, said: Reading, emit: Emit) -> None:
        self.asked, memory.question = memory.question, None
        if chosen := _choice_named_by_position(self.asked, text):
            text, said = chosen, replace(read(chosen, said.restaurants), hinglish=said.hinglish)
        self.memory, self.person, self.text = memory, person, text
        self.just_asked = self.asked is not None and self.asked.kind == "open"
        self.said = memory.finish_wish(said, is_answer=self.just_asked)
        self.cart: dict[str, Any] = {}
        self.seen: dict[str, dict[str, Any]] = {}
        """Every dish a tool returned in this turn, by id. Cards are drawn from these, never from a model's words."""

        self.reply = ""
        self.tools: list[ToolTrace] = []
        self.card: Card | None = None
        self.usage: Usage | None = None
        self.changed = self.over = self.tried_to_order = self.asked_for_more = False
        self.starts_again = False
        """The user swaps the only dish in the cart for one from elsewhere, so there is nothing to ask about."""
        self._shop: Shop
        self._emit = emit

    # ── The decision ────────────────────────────────────────────────────────

    async def take(self, shop: Shop, planner: Planner, confirmed: str | None = None, saw_question: bool = True) -> None:
        self._shop = shop
        asked, said, memory = self.asked if saw_question else None, self.said, self.memory
        has_model = planner.view.kind == "model"

        # A button press carries the id it belongs to. An id that is not the open question orders nothing. An empty one
        # comes from the button on the cart, which only wants to see the order.
        if confirmed is not None:
            if asked and asked.kind == "order" and asked.confirmation_id == confirmed:
                return await self._place(confirmed)
            return await self._show_cart_or_ask(lines.OLD_QUESTION if confirmed else None)

        # "Yes", "no", "wait": the whole message is one of these words, and it answers the question on screen.
        # "Cancel" is such a no while we are asking about an order. After that it means the order on its way.
        # So does "cancel my order" at any time, because the time for that is short.
        names_an_order = said.order_id or "order" in plain(self.text).split()
        may_be_an_answer = not said.wants_cancel or (asked and asked.kind == "order" and not names_an_order)
        if may_be_an_answer and (heard := answer(self.text)):
            is_for_the_model = has_model and await self._was_asked_by_the_model(asked)
            if not is_for_the_model and await self._hear(heard, asked):
                return None

        if not self.cart:
            await self._look_in_cart()
        is_about_one_dish = bool(self.items) and said.quantity_is == "add" and not said.means_the_total
        new_limits = memory.take_in(said, only_this_dish=is_about_one_dish)
        was_about_allergy = asked is not None and asked.lead_in != ""
        is_about_an_order = said.wants_cancel or said.wants_tracking
        if was_about_allergy and not (said.avoid or said.avoid_other or is_about_an_order):
            self.say(lines.NOTHING_LEFT_OUT)
        if said.city and said.city != self.person.city:
            self.say(lines.OTHER_CITY, city=self.person.city)
        for thing in said.cannot_pass_on:
            self.say(lines.CANNOT_PASS_ON[thing])
        only_that = replace(said, cannot_pass_on=(), city=None).says_nothing and not self._picked_from_card()
        if self.reply and only_that:
            return await (self._show_order() if self.items else self.ask_what())

        # "Cancel" with a dish in it is an edit. Without one it is about an order.
        if said.wants_cancel and not self._names_something_in_cart():
            return await self._cancel(asked)
        if said.asks_if_ordered:
            if self.items:
                return await self._show_cart_or_ask(lines.NOT_YET)
            return self.write((await self._call("track_order", {})).message)

        # Nothing to search for: ask, but only once. The answer is acted on even if it is vague too.
        is_known = self.person.avoid and re.search(r"\bmy allerg(?:y|ies)\b", plain(self.text))  # "my allergy is mild"
        if said.unnamed_allergy and not (was_about_allergy or is_known):
            choices = ["Peanuts", "Nuts", "Dairy", "Gluten"]
            return self.ask(self.line(lines.WHICH_ALLERGY), choices, lead_in="allergic to")
        takes_it = said.quantity or (said.says_nothing and _TAKE_IT.search(plain(self.text)))
        if (picked := self._picked_from_card()) or (takes_it and self._only_offered_one()):
            await self._add_offered(picked or memory.offered[0])
        elif asked and self._fits_several_offers():
            return self.which_offer(asked)
        elif (said.wants_cart or (said.asks_how_long and self.items)) and not said.names_food:
            return await self._show_cart_or_ask()
        elif said.is_vague and not self.just_asked and not self._is_about_the_cart(asked):
            return await self.ask_what()
        elif said.quantity and not self.items and not said.is_searchable:
            return await self.ask_what(lines.HOW_MANY_OF_WHAT, number=said.quantity)
        elif not self.items and not said.is_searchable and (rules := self._rules_in_message()):
            self.write(rules)  # "I am allergic to nuts", and nothing else
            return await self.ask_what()
        else:
            await planner.act(self)

        # Whatever the planner did, code has the last word: what is in the cart, what it costs, and the question.
        if self.over:
            return None
        answered_model = has_model and self.just_asked
        about_the_cart = self.changed or new_limits or answered_model or (asked and asked.kind == "order")
        if self.items and (about_the_cart or (said.is_searchable and not self.reply)):
            is_silent = not (self.changed or self.reply)
            if is_silent and (said.says_nothing or said.quantity):  # or the question would look like a change
                self.say(lines.NOTHING_CHANGED)
            elif is_silent and (rules := self._rules_in_message()):
                self.write(rules)
            return await self._show_order()
        if not self.reply and asked and asked.kind == "offer":
            return self.which_offer(asked)
        if not self.reply:
            self.say(lines.NOT_UNDERSTOOD)
        return None

    async def _was_asked_by_the_model(self, asked: Question | None) -> bool:
        """A model asks things of its own, such as "shall I add it?", and a bare yes or no is for the model then. With
        food in the cart and no question of its own open, a yes shows the order again."""
        if asked:
            return asked.kind == "open" and not (asked.dish_id or asked.cancels)
        await self._look_in_cart()
        return not self.items

    def _is_about_the_cart(self, asked: Question | None) -> bool:
        """ "I would like my order now" is vague, but not while we ask whether to place one. "Something else" is vague
        too, but not with food in the cart."""
        words = plain(self.text)
        is_about_the_order = asked is not None and asked.kind == "order" and "order" in words.split()
        return is_about_the_order or bool(self.items and _SOMETHING_ELSE.fullmatch(words))

    def _rules_in_message(self) -> str:
        """What a message that asks for nothing told us about the person."""
        said = self.said
        unwanted = [*map(allergen_label, sorted(said.avoid)), *sorted(said.avoid_other)]
        unwanted += sorted(said.without | said.without_cuisines)
        noted = [self.line(lines.NOTED_DIET, diet=DIET_LABELS[said.diet])] if said.diet else []
        noted += [self.line(lines.NOTED, things=" or ".join(unwanted))] if unwanted else []
        return " ".join(noted)

    async def _hear(self, heard: Heard, asked: Question | None) -> bool:
        """Acts on a bare yes, no or wait. False if it answers nothing, so it is read like any other message."""
        match heard, asked.kind if asked else None:
            case "yes", "order":
                assert asked is not None
                await self._place(asked.confirmation_id)
            case "no", "order":
                self.say(lines.KEPT)
            case "hold", "order":
                self.say(lines.NO_RUSH)
            case "yes", "replace":
                assert asked is not None
                await self._add_and_show(asked.dish_id, asked.quantity, start_again=True)
            case _, "replace":
                await self._show_cart_or_ask(lines.CART_STAYS)
            case "yes", "offer" if len(self.memory.offered) > 1:  # a yes never chooses between dishes
                assert asked is not None
                self.which_offer(asked)
            case "yes", "offer":
                await self._look_in_cart()
                await self._add_offered(self.memory.offered[0])
            case "yes", "open" if asked and asked.dish_id:
                if asked.edit:  # "Should I take it out?"
                    out = await self._call("update_cart_item", {"dish_id": asked.dish_id, "quantity": 0})
                    await self._show_order_after(out)
                else:  # "Your usual, or something else?"
                    await self._add_and_show(asked.dish_id, 1)
            case "yes", "open" if asked and asked.cancels:
                await self._cancel_order(asked.cancels)
            case "no", "offer":
                self.say(lines.WHAT_INSTEAD)
            case (("no" | "hold"), _):
                self.say(lines.OKAY)
            case (_, "open") | ("weak", None):
                return False
            case "yes", None if self.said.is_vague:  # "I want to order" can also begin a conversation
                await self._look_in_cart()
                if not self.items:
                    return False
                await self._show_order()
            case _:
                await self._show_cart_or_ask(lines.NOT_YET if asked else None)
        return True

    # ── What planners can do ────────────────────────────────────────────────

    async def shop_tools(self) -> list[Tool]:
        return await self._shop.tools()

    async def use(self, tool: str, args: dict[str, Any]) -> Result:
        """The only way from a planner to the shop. The user's limits are added here, so forgetting them is
        impossible, and what a planner may not do is refused here, so asking it nicely is not needed."""
        if tool not in PLANNER_TOOLS:
            return Result(False, {"ok": False, "error": "NOT_ALLOWED", "message": f"You cannot use {tool}."})
        args = self._with_limits(tool, {name: value for name, value in args.items() if name != "replace_cart"})
        if tool == "add_to_cart" and self.said.quantity_is == "set" and self.line_of(str(args.get("dish_id"))):
            message = "It is already in the cart. To set the number, use update_cart_item."
            return Result(False, {"ok": False, "error": "ALREADY_IN_CART", "message": message})
        result = await self._call(tool, args)
        if result.error == "OTHER_RESTAURANT_IN_CART" and self.starts_again:
            return await self._call(tool, args | {"replace_cart": True})
        if result.error == "OTHER_RESTAURANT_IN_CART":
            dish = self.seen.get(args["dish_id"], {})
            portions = int(args.get("quantity") or 1)  # the shop has checked it
            name = lines.portions(dish.get("name", "the new dish"), portions)
            self.say(lines.START_AGAIN, current=result.body["cart_restaurant"], dish=name)
            self.card = ChoicesCard(options=["Yes", "No"])
            self.memory.question = Question(kind="replace", dish_id=args["dish_id"], quantity=portions)
            self.over = True
        return result

    def ask(
        self,
        question: str,
        options: list[str],
        edit: Edit | None = None,
        about: str = "",
        cancels: str = "",
        lead_in: str = "",
    ) -> None:
        """One question, and the turn is over. What was already said is kept for the answer. `about` is the dish that
        a bare yes adds, or takes out when that is the edit. `cancels` is the order that a bare yes cancels."""
        self.write(question)
        self.wait_for_answer(options, edit, about, cancels, lead_in)

    def wait_for_answer(
        self, options: list[str], edit: Edit | None = None, about: str = "", cancels: str = "", lead_in: str = ""
    ) -> None:
        """The question is already in the reply."""
        self.card = ChoicesCard(options=options[:4]) if options else None
        self.memory.question = Question(
            kind="open", choices=options[:4], edit=edit, dish_id=about, cancels=cancels, lead_in=lead_in
        )
        self.memory.keep_wish(self.said)
        self.over = True

    def offer(self, words: str, dish_ids: list[str], instead_of: str = "", refused: str = "") -> None:
        """Shows up to three dishes to choose from and changes nothing."""
        different: dict[tuple[str, str], dict[str, Any]] = {}  # a tap sends these two names, so each pair comes once
        for dish in (self.seen[i] for i in dish_ids if i in self.seen):
            different.setdefault((dish["name"], dish["restaurant_name"]), dish)
        dishes = list(different.values())[:3]
        self.write(words)
        self.over = True
        if dishes:
            self.card = DishesCard(dishes=dishes)
            self.memory.offered = [Offer.model_validate(dish) for dish in dishes]
            quantity = self.said.quantity or 1
            self.memory.question = Question(kind="offer", dish_id=instead_of, quantity=quantity, refused=refused)

    def refuse_again(self, asked: Question) -> None:
        """ "Add it anyway" after a no gets the same no, and the dishes that are possible stay on offer."""
        self.write(asked.refused)
        self.say(lines.NO_WAY_AROUND)
        self.which_offer(asked)

    async def ask_what(self, question: Line = lines.WHAT_MOOD, **values: object) -> None:
        """The one clarifying question. Every choice on it can really be ordered by this user, right now."""
        history = await self.use("get_order_history", {"limit": 1})
        has_new_rules = self.memory.diet or self.memory.avoid or self.memory.avoid_other
        dishes = [] if has_new_rules else history.body.get("usual", [])
        usual = next((dish for dish in dishes if dish["can_order_now"]), None)
        nearby = await self.use("search_restaurants", {"limit": 10})
        cuisines = dict.fromkeys(r["cuisine"] for r in nearby.body.get("restaurants", []))
        unwanted = {thing.lower() for thing in self.memory.without}
        choices = [cuisine for cuisine in cuisines if cuisine.lower() not in unwanted]
        if not usual:
            return self.ask(self.line(question, **values), choices)
        choices = [f"My usual {usual['name']}", *choices]
        if question is not lines.WHAT_MOOD:
            return self.ask(self.line(question, **values), choices)
        about_usual = self.line(lines.USUAL_OR_ELSE, dish=usual["name"], restaurant=usual["restaurant_name"])
        return self.ask(about_usual, choices, about=usual["dish_id"])

    def write(self, text: str) -> None:
        """A sentence of its own."""
        self.stream((" " if self.reply and not self.reply.endswith(" ") else "") + text)

    def stream(self, delta: str) -> None:
        self.reply += delta
        self._emit("text", TextDelta(delta=delta))

    def say(self, line: Line, **values: object) -> None:
        self.write(self.line(line, **values))

    def line(self, line: Line, **values: object) -> str:
        return (line.hinglish if self.said.hinglish else line.english).format(**values)

    @property
    def items(self) -> list[dict[str, Any]]:
        return self.cart.get("items", [])

    def may_eat(self, dish: dict[str, Any]) -> bool:
        """Whether a dish fits the food rules said in this chat. The ones in the profile are checked by the shop."""
        kept = self.memory
        eater = Eater(kept.diet or "nonveg", frozenset(kept.avoid), frozenset(kept.avoid_other))
        is_jain = dish.get("jain_friendly", True)  # a line in the cart does not say, and the preview checks it
        return not problems(DishFacts(dish["name"], dish["veg_type"], is_jain, dish["allergens"]), eater)

    def line_of(self, dish_id: str) -> dict[str, Any] | None:
        return next((item for item in self.items if item["dish_id"] == dish_id.upper()), None)

    # ── Limits ──────────────────────────────────────────────────────────────

    def _with_limits(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        said, kept = self.said, self.memory
        if tool == "search_restaurants":
            args = {"min_rating": said.min_rating, "sort_by": said.sort_by} | args
            if not {"min_spice", "max_spice"} & args.keys():  # "a spicy dosa and a mild vada" are two searches
                args |= {"min_spice": said.min_spice, "max_spice": said.max_spice}
            if args.get("min_spice") is None and args.get("max_spice") is None:
                args["max_spice"] = kept.max_spice
            whole = said.max_total or kept.max_total
            share = whole // (said.quantity or 1) if whole else None
            args["max_price"] = _lowest(args.get("max_price"), said.max_each or kept.max_each, share)
        elif tool in ("add_to_cart", "update_cart_item"):
            limit = self._limit_on_total(tool, args)
            # A model repeats the limit it was told about, also when that one has just given way to "make it two".
            is_the_old_one = self.asked_for_more and args.get("max_total") == kept.max_total
            args["max_total"] = limit if is_the_old_one else _lowest(args.get("max_total"), limit)
        elif tool != "preview_order":
            return args
        args["max_eta_minutes"] = _lowest(args.get("max_eta_minutes"), kept.max_eta)
        args["diet"] = strictest(args.get("diet"), kept.diet) or args.get("diet")
        asked = args.get("exclude_allergens") or []
        asked = [asked] if isinstance(asked, str) else asked  # some models write "peanut, dairy"
        args["exclude_allergens"] = sorted({*map(str, asked), *kept.avoid, *kept.avoid_other})
        return {name: value for name, value in args.items() if value not in (None, [], "")}

    def _limit_on_total(self, tool: str, args: dict[str, Any]) -> int | None:
        """A limit in this message is a limit. An older one on the whole order gives way when the user clearly asks for
        more food ("make it two", "add a vada"): they are told that it is above it, and still have to say yes."""
        said, kept = self.said, self.memory
        changes_a_line = tool == "update_cart_item"
        line = self.line_of(str(args.get("dish_id"))) if changes_a_line else None
        the_rest = self.cart.get("total", 0) - (line["line_total"] if line else 0)
        portions = _whole_number(args.get("quantity")) or (line["quantity"] if line else 1)
        each = said.max_each or kept.max_each
        limit_on_these = the_rest + each * portions if each else None

        wants_more = changes_a_line and said.quantity and not args.get("swap_for_dish_id")
        if not self.items or not (wants_more or (not changes_a_line and said.quantity_is == "add")):
            return _lowest(limit_on_these, kept.max_total)
        self.asked_for_more = not said.max_total
        if said.max_total and not changes_a_line and not said.means_the_total:  # "add a vada under 100"
            return _lowest(limit_on_these, the_rest + said.max_total)
        return _lowest(limit_on_these, said.max_total)

    # ── What only this file does ────────────────────────────────────────────

    async def _show_order(self) -> None:
        """Preview, card, question. Nothing can be ordered that was not shown here."""
        limit = self.memory.max_total
        is_new = limit is not None and limit == self.said.max_total and not self.asked_for_more
        args = {"max_total": limit} if is_new else {}  # a limit in this message is kept, an older one only mentioned
        shown = await self._call("preview_order", self._with_limits("preview_order", args))
        if not shown.ok:
            self._say_what_is_in_the_way(shown)
            return
        if limit and shown.body["total"] > limit:
            self.say(lines.ABOVE_YOUR_LIMIT, limit=limit)
            if self.asked_for_more:  # after "make it two" the old limit is about one portion
                self.memory.max_total, self.memory.max_each = None, _lowest(self.memory.max_each, limit)
        for warning in shown.body["warnings"]:
            self.write(warning)
        if shown.body["is_second_confirmation"]:
            question = lines.ASK_ONCE_MORE
        else:
            question = lines.ASK_BIG_ORDER if shown.body["requires_second_confirmation"] else lines.ASK_ORDER
        self.say(question, total=shown.body["total"], minutes=shown.body["eta_minutes"])
        self.card = PreviewCard(preview=_without_message(shown.body))
        self.memory.question = Question(kind="order", confirmation_id=shown.body["confirmation_id"])
        self.over = True

    async def _show_order_after(self, change: Result) -> None:
        if change.ok and not self.items:
            self.say(lines.CART_EMPTY)
        elif change.ok:
            await self._show_order()
        elif not self.over:
            self.write(change.message)

    def _say_what_is_in_the_way(self, refused: Result) -> None:
        """The cart became impossible, for example because the user just mentioned an allergy or a new limit."""
        if refused.error == "OVER_LIMIT":
            self.write(refused.message)
            return self.say(lines.OTHER_LIMIT_OR_CHANGE)
        dish = self.line_of(refused.body.get("dish_id", ""))
        if not dish:
            return self.write(refused.message)
        if refused.error in ("RESTAURANT_CLOSED", "OUT_OF_AREA"):
            return self.ask(refused.message, ["Empty the cart"])
        remove = Edit(kind="remove", old=dish["name"])
        question = f"{refused.message} {self.line(lines.TAKE_IT_OUT)}"
        return self.ask(question, [f"Remove the {dish['name']}"], remove, about=dish["dish_id"])

    async def _place(self, confirmation_id: str) -> None:
        """One attempt per yes. If the shop wants to ask again, the user is asked again."""
        self.tried_to_order = True
        placed = await self._call("place_order", {"confirmation_id": confirmation_id})
        if placed.ok:
            order = placed.body
            self.say(
                lines.PLACED,
                order_id=order["order_id"],
                restaurant=order["restaurant"]["name"],
                minutes=order["eta_minutes"],
            )
            self.memory.start_over()
            if rules := self._rules_only_said_here():
                self.say(lines.KEPT_FOR_THIS_CHAT, rules=" and ".join(rules))
        elif placed.error == "SECOND_CONFIRMATION_REQUIRED":
            await self._show_order()
        elif placed.error in ("CART_CHANGED", "CONFIRMATION_EXPIRED"):
            self.write(placed.message)
            await self._show_order()
        else:
            self.write(placed.message)

    def _rules_only_said_here(self) -> list[str]:
        """The food rules this chat keeps on top of the profile."""
        diet = strictest(self.person.diet, self.memory.own_diet)
        rules = [f"{DIET_LABELS[diet]} food only"] if diet and diet != self.person.diet else []
        avoided = [*map(allergen_label, self.memory.avoid), *self.memory.avoid_other]
        new = [thing for thing in avoided if thing not in self.person.avoid]
        return [*rules, *([f"nothing with {' or '.join(new)}"] if new else [])]

    async def _cancel(self, asked: Question | None) -> None:
        """ "Cancel" can mean the question on screen or an order on its way."""
        past = await self._call("get_order_history", {"limit": 5})
        orders = past.body.get("orders", [])
        running = [order["order_id"] for order in orders if order["can_cancel"]]
        if self.said.order_id:
            order_id = self.said.order_id
        elif asked and asked.kind == "order":
            self.say(lines.KEPT)
            if running:
                self.say(lines.OTHER_ORDER_UNTOUCHED, order_id=running[0])
            return None
        elif len(running) > 1:
            return self.ask(self.line(lines.CANCEL_WHICH), [f"Cancel {order_id}" for order_id in running])
        elif running:
            order_id = running[0]
        elif orders and orders[0]["status"] not in ("DELIVERED", "CANCELLED"):
            order_id = orders[0]["order_id"]  # too late, and the shop says why
        elif asked:
            return self.say(lines.OKAY)
        else:
            return self.say(lines.NOT_ORDERED_CART_STAYS if self.items else lines.NOTHING_TO_CANCEL)
        return await self._cancel_order(order_id)

    async def _cancel_order(self, order_id: str) -> None:
        cancelled = await self._call("cancel_order", {"order_id": order_id})
        self.write(self.line(lines.CANCELLED, order_id=order_id) if cancelled.ok else cancelled.message)

    async def _show_cart_or_ask(self, first: Line | None = None) -> None:
        if not self.cart:
            await self._look_in_cart()
        if self.items:
            if first:
                self.say(first)
            await self._show_order()
        else:
            self.say(lines.NOTHING_WAITING if first in (None, lines.NOT_YET) else first)

    async def _look_in_cart(self) -> None:
        self.cart = (await self._call("view_cart", {})).body

    def _names_something_in_cart(self) -> bool:
        words = set(self.said.dish_words)
        return any(words & names_of(item["name"], item["veg_type"]) for item in self.items)

    # ── Dishes on the last card ─────────────────────────────────────────────

    def _picked_from_card(self) -> Offer | None:
        """ "The second one", or a tap on a card, which sends the dish and the restaurant by name."""
        if not (self.asked and self.asked.kind in ("offer", "open")):
            return None
        text, offered = self.text.lower(), self.memory.offered
        named = [o for o in offered if o.name.lower() in text and o.restaurant_name.lower() in text]
        if named:
            return max(named, key=lambda offer: len(offer.name))  # "Masala Dosa" is also in "Masala Dosa (Large)"
        if self.asked.kind != "offer":
            return None
        if self.said.you_choose and offered and not self.said.names_food:
            return offered[0]
        if self.said.dish_words:  # "the chicken one"
            fitting = [o for o in offered if set(self.said.dish_words) <= names_of(o.name, "")]
            return fitting[0] if len(fitting) == 1 else None
        words = plain(self.text)
        if re.search(r"\b(?:not|no|nahi|except|but)\b", words):  # "not the first one"
            return None
        if number := self._number_on_card():
            return offered[number - 1] if number <= len(offered) else None
        if alike := self._offered_like_that():
            return alike[0] if len(alike) == 1 else None
        position = _position(words)
        return offered[position] if position is not None and position < len(offered) else None

    def _number_on_card(self) -> int | None:
        """ "2" or "option 2" after a card with several dishes is the second one, and not two of something."""
        several = self.asked is not None and self.asked.kind == "offer" and len(self.memory.offered) > 1
        found = _JUST_A_NUMBER.fullmatch(plain(self.text)) if several else None
        return int(found[1]) if found else None

    def _offered_like_that(self) -> list[Offer]:
        """ "The South Indian one", "the spicy one", "the cheapest one"."""
        said, offered = self.said, self.memory.offered
        words = plain(self.text)
        if len(words.split()) > 5 or not re.search(r"\b(?:one|wal[aei])\b", words):
            return []
        if re.search(r"\b(?:is|any|milder|spicier|cheaper|faster|less|more|kam|zyada|aur)\b", words):
            return []  # "is there a milder one" asks for another dish
        if said.cuisine:
            return [offer for offer in offered if offer.cuisine == said.cuisine]
        if said.min_spice:
            return [o for o in offered if o.spice_level == max(other.spice_level for other in offered)]
        if said.max_spice is not None:
            return [o for o in offered if o.spice_level == min(other.spice_level for other in offered)]
        if said.sort_by == "price":
            return [o for o in offered if o.price == min(other.price for other in offered)]
        return []

    def _fits_several_offers(self) -> bool:
        """ "The South Indian one", and two of them are."""
        after_a_card = self.asked is not None and self.asked.kind == "offer" and not self.said.dish_words
        return after_a_card and len(self._offered_like_that()) > 1

    def _only_offered_one(self) -> bool:
        """ "Make it two" right after one dish was suggested means two of that dish."""
        offered = self.asked is not None and self.asked.kind == "offer" and len(self.memory.offered) == 1
        return offered and not self.said.is_searchable

    async def _add_offered(self, dish: Offer) -> None:
        asked = self.asked
        quantity = (not self._number_on_card() and self.said.quantity) or (asked.quantity if asked else 1)
        if asked and asked.kind == "offer" and self.line_of(asked.dish_id):
            args = {"dish_id": asked.dish_id, "swap_for_dish_id": dish.dish_id}
            return await self._show_order_after(await self.use("update_cart_item", args))
        return await self._add_and_show(dish.dish_id, quantity)

    async def _add_and_show(self, dish_id: str, quantity: int, start_again: bool = False) -> None:
        """What a yes to a dish does. It may empty the cart, which no planner can, because the user was asked."""
        args: dict[str, Any] = {"dish_id": dish_id, "quantity": quantity}
        if start_again:
            added = await self._call("add_to_cart", self._with_limits("add_to_cart", args) | {"replace_cart": True})
        else:
            added = await self.use("add_to_cart", args)
        if added.ok and (line := self.line_of(dish_id)):
            shop = self.cart["restaurant"]["name"]
            self.say(lines.PICKED, dish=lines.portions(line["name"], quantity), restaurant=shop)
        await self._show_order_after(added)

    def which_offer(self, asked: Question) -> None:
        self.say(lines.WHICH_ONE)
        self.card = ChoicesCard(options=[f"{o.name} from {o.restaurant_name}" for o in self.memory.offered])
        self.memory.question = asked

    # ── Tool calls ──────────────────────────────────────────────────────────

    async def _call(self, tool: str, args: dict[str, Any]) -> Result:
        trace = ToolTrace(id=f"t{len(self.tools) + 1}", tool=tool, label=label(tool, args), args=args)
        self.tools.append(trace)
        self._emit("tool", trace)
        started = time.perf_counter()
        result = await self._shop.call(tool, args)
        trace.ms = round((time.perf_counter() - started) * 1000)
        trace.status, trace.summary = "ok" if result.ok else "refused", result.message
        self._emit("tool", trace)
        if result.ok:
            self._learn_from(tool, args, result.body)
        return result

    def _learn_from(self, tool: str, args: dict[str, Any], body: dict[str, Any]) -> None:
        for shop in body.get("restaurants", []):
            self._have_seen(shop, shop["matching_dishes"])
        if tool == "get_menu":
            self._have_seen(body["restaurant"], body["dishes"])
        for dish in body.get("alternatives", []):
            self.seen[dish["dish_id"]] = dish
        if tool in ("add_to_cart", "update_cart_item"):
            line = args.get("swap_for_dish_id") or args["dish_id"]
            self.memory.last_dish_id = "" if self.changed and line != self.memory.last_dish_id else line
            self.cart, self.changed = body, True
        if tool in ("place_order", "track_order", "cancel_order"):
            self.card = OrderCard(order=_without_message(body))

    def _have_seen(self, shop: dict[str, Any], dishes: list[dict[str, Any]]) -> None:
        place = {"restaurant_id": shop["restaurant_id"], "restaurant_name": shop["name"], "cuisine": shop["cuisine"]}
        self.seen |= {dish["dish_id"]: dish | place for dish in dishes}


_POSITIONS = {
    0: r"first|1st|pehl[aei]",
    1: r"second|2nd|doosr[aei]|dusr[aei]",
    2: r"third|3rd|teesr[aei]",
    -1: r"last|aakhri",
}
_SOMETHING_ELSE = re.compile(r"(?:(?:no|ok|i|want|get|give|show|me) )*something else(?: please)?")
_TAKE_IT = re.compile(
    r"^(?:(?:ok|okay|yes|sure|just) )*(?:(?:add|order|send|get|take|give me|i want) (?:it|that|this)\b|(?:1|one|ek)\b)"
)
_JUST_A_NUMBER = re.compile(r"(?:(?:the|option|number|no|choice) )*([1-9])(?: (?:please|number|wal[aei]))*")


def _position(words: str) -> int | None:
    """ "The second one", "pehla wala". "The first two" is no single one."""
    is_long = len(words.split()) > 5 and not re.search(r"\b(?:one|wal[aei])\b", words)
    if is_long or re.search(r"\b(?:not|no|nahi|except|but|\d)\b", words):
        return None
    return next((n for n, position in _POSITIONS.items() if re.search(rf"\b(?:{position})\b", words)), None)


def _choice_named_by_position(asked: Question | None, text: str) -> str | None:
    position = _position(plain(text)) if asked and asked.choices else None
    return asked.choices[position] if asked and position is not None and position < len(asked.choices) else None


def _whole_number(written: Any) -> int:
    """A model may write anything as a quantity. The shop refuses what is no number, so here it only counts as none."""
    return written if isinstance(written, int) and written > 0 else 0


def _lowest(asked: Any, *limits: int | None) -> Any:
    """A model may ask for less than the user allows, never for more. What is no number goes on, and is refused."""
    given = [limit for limit in (asked, *limits) if limit]
    try:
        return min(map(int, given), default=None)
    except (TypeError, ValueError):
        return asked


def _without_message(body: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in body.items() if name not in ("ok", "message")}
