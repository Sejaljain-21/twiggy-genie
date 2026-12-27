"""What the shop shows to the outside. The web app and the MCP tools use the same shapes."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, PlainSerializer

from twiggy.domain.lifecycle import Status, Step
from twiggy.domain.sizes import SECOND_YES_ABOVE

Utc = Annotated[datetime, PlainSerializer(lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ"), when_used="json")]
VegType = Literal["veg", "egg", "nonveg"]


class Answer(BaseModel):
    """Every tool result starts with these two."""

    ok: Literal[True] = True
    message: str = Field(description="What happened, in one or two sentences.")


class RestaurantView(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str
    city: str
    rating: float
    is_open: bool = Field(description="Whether it takes orders right now.")
    usual_hours: str
    distance_km: float
    about: str


class DishView(BaseModel):
    dish_id: str
    name: str
    price: int = Field(description="Rupees for one portion. There are no other charges.")
    veg_type: VegType
    jain_friendly: bool
    spice_level: int = Field(description="0 (none) to 5 (very hot).")
    allergens: list[str]
    prep_minutes: int
    eta_minutes: int | None = Field(description="Minutes to this user's door. Empty if it cannot be delivered there.")
    rating: float


class DishHit(DishView):
    cuisine: str
    restaurant_id: str
    restaurant_name: str


class RestaurantHit(RestaurantView):
    matching_dishes: list[DishView] = Field(description="Best matches, already checked against this user's profile.")
    more_dishes: int = Field(description="How many more dishes here match.")


class SearchView(Answer):
    restaurants: list[RestaurantHit]
    total_restaurants: int
    total_dishes: int
    filters: list[str] = Field(description="Every rule that was applied, including the user's profile.")
    hidden: list[str] = Field(description="Matching dishes that were left out, and why.")
    alternatives: list[DishHit] = Field(description="Only when nothing matched: safe dishes that come close.")


class ShopCard(RestaurantView):
    """A restaurant in the list, before anyone has searched. All of this counts only what this person may eat."""

    dishes_for_you: int
    known_for: list[str]
    price_from: int | None
    eta_from: int | None
    eta_to: int | None


class NearbyView(BaseModel):
    restaurants: list[ShopCard]
    dishes: list[str]
    filters: list[str]


class MenuDish(DishView):
    can_order: bool
    blocked_by: list[str] = Field(description="Why this user cannot order it.")


class MenuView(Answer):
    restaurant: RestaurantView
    dishes: list[MenuDish]


# ── Cart ────────────────────────────────────────────────────────────────────


class ShopView(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str
    is_open: bool


class LineView(BaseModel):
    line_id: int
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    veg_type: VegType
    spice_level: int
    allergens: list[str]
    added_by: str | None = Field(description="The friend who added it to a group order.")


class LineProblem(BaseModel):
    dish_id: str
    name: str
    reason: str


class OrderRulesView(BaseModel):
    diet: str | None
    avoid: list[str]


class GuestName(BaseModel):
    name: str


class GroupView(BaseModel):
    code: str
    url: str
    expires_at: Utc
    guests: list[GuestName]


class CartView(BaseModel):
    restaurant: ShopView | None
    items: list[LineView]
    item_count: int
    total: int
    eta_minutes: int | None
    budget: int | None = Field(description="The user's usual budget. A guide, not a limit.")
    over_budget: bool
    order_rules: OrderRulesView = Field(description="Rules said for this order only, on top of the profile.")
    problems: list[LineProblem] = Field(description="Lines that must be removed before ordering.")


class CartAnswer(CartView, Answer):
    pass


class LiveCart(CartView):
    group: GroupView | None


class PreviewView(BaseModel):
    confirmation_id: str = Field(description="Pass this to place_order after the user says yes. Works once.")
    expires_at: Utc
    restaurant: ShopView
    items: list[LineView]
    item_count: int
    total: int
    eta_minutes: int
    deliver_to: str
    budget: int | None
    over_budget: bool
    requires_second_confirmation: bool = Field(description=f"Above ₹{SECOND_YES_ABOVE:,} the user is asked twice.")
    is_second_confirmation: bool
    warnings: list[str] = Field(description="Tell the user about each of these.")
    question: str = Field(description="What to ask the user before calling place_order.")


class PreviewAnswer(PreviewView, Answer):
    pass


# ── Orders ──────────────────────────────────────────────────────────────────


class OrderShop(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str


class OrderItem(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    added_by: str | None


class OrderStep(BaseModel):
    status: Step
    at: Utc
    done: bool


class OrderView(BaseModel):
    order_id: str
    status: Status
    restaurant: OrderShop
    items: list[OrderItem]
    total: int
    deliver_to: str
    eta_minutes: int
    placed_at: Utc
    arrives_at: Utc = Field(description="When the simulated delivery arrives.")
    can_cancel: bool
    cancel_until: Utc
    next_change_at: Utc | None
    sim_speed: float = Field(description="Deliveries are simulated this many times faster than real time.")
    steps: list[OrderStep]


class OrderAnswer(OrderView, Answer):
    pass


class UsualView(BaseModel):
    dish_id: str
    name: str
    veg_type: VegType
    restaurant_id: str
    restaurant_name: str
    times: int
    last_ordered_at: Utc
    price: int
    can_order_now: bool


class HistoryView(BaseModel):
    orders: list[OrderView]
    usual: list[UsualView] = Field(description="Dishes ordered more than once, most ordered first.")


class HistoryAnswer(HistoryView, Answer):
    pass


# ── Group order, as a friend sees it ────────────────────────────────────────


class GroupDish(DishView):
    can_order: bool
    note: str | None


class GuestItem(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class GroupPage(BaseModel):
    host_name: str
    restaurant: RestaurantView
    closed: bool
    expires_at: Utc
    me: GuestName | None
    dishes: list[GroupDish]
    my_items: list[GuestItem]
