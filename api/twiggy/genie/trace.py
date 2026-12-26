"""Turns tool calls into words a person can follow while Genie works."""

from typing import Any

_PLAIN = {
    "get_menu": "Reading the menu",
    "add_to_cart": "Adding to your cart",
    "update_cart_item": "Changing your cart",
    "view_cart": "Looking at your cart",
    "preview_order": "Checking the order",
    "place_order": "Placing the order",
    "track_order": "Finding your order",
    "cancel_order": "Cancelling the order",
    "get_order_history": "Looking at your past orders",
}


def label(tool: str, args: dict[str, Any]) -> str:
    if tool != "search_restaurants":
        return _PLAIN.get(tool, tool)
    spice = "spicy " if args.get("min_spice") else "mild " if args.get("max_spice") is not None else ""
    what = args.get("query") or (f"{args['cuisine']} food" if args.get("cuisine") else "food")
    words = f"Looking for {spice}{what}"
    if args.get("max_price"):
        words += f" up to ₹{args['max_price']:,}"
    if args.get("max_eta_minutes"):
        words += f" within {args['max_eta_minutes']} minutes"
    return words
