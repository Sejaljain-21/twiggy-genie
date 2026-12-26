"""Every "no" in the system.

The code is for programs, the message is for people, and next_step is for an assistant: when something can be done, it
names the tool that gets things moving again. The web app shows only the message.
"""

from collections.abc import Mapping
from typing import Any, Literal

Code = Literal[
    "INVALID_INPUT",
    "NOT_FOUND",
    "UNAUTHORIZED",
    "FORBIDDEN",
    "RATE_LIMITED",
    "ALLERGEN_CONFLICT",
    "DIET_CONFLICT",
    "RESTAURANT_CLOSED",
    "OUT_OF_AREA",
    "OTHER_RESTAURANT_IN_CART",
    "QUANTITY_LIMIT",
    "CART_EMPTY",
    "NOT_IN_CART",
    "OVER_LIMIT",
    "CONFIRMATION_INVALID",
    "CONFIRMATION_EXPIRED",
    "CONFIRMATION_USED",
    "CART_CHANGED",
    "SECOND_CONFIRMATION_REQUIRED",
    "TOO_LATE_TO_CANCEL",
    "INTERNAL",
]


class Refusal(Exception):
    def __init__(self, code: Code, message: str, next_step: str = "", **details: Any) -> None:
        super().__init__(message)
        self.code: Code = code
        self.message = message
        self.next_step = next_step
        self.details = details


CANNOT_BE_STORED = "Nothing was done, because something in it cannot be stored."
"""The database's answer to half an emoji, a NUL character or an endless number."""

_WRONG = {
    "missing": "The {field} is missing",
    "greater_than": "The {field} must be more than {gt}",
    "greater_than_equal": "The {field} must be at least {ge}",
    "less_than_equal": "The {field} can be at most {le}",
    "string_too_short": "The {field} needs at least {min_length} characters",
    "string_too_long": "The {field} can have at most {max_length} characters",
    "too_long": "The {field} can have at most {max_length} entries",
    "string_type": "The {field} must be text",
    "int_type": "The {field} must be a whole number",
    "int_parsing": "The {field} must be a whole number",
    "int_from_float": "The {field} must be a whole number",
    "json_invalid": "The request is not valid JSON",
}


def what_is_wrong(error: Mapping[str, Any]) -> str:
    """A sentence about one of Pydantic's errors, which are written for programmers."""
    field = next((str(part) for part in error["loc"] if part != "body"), "request")
    if words := _WRONG.get(error["type"]):
        return words.format(field=field, **error.get("ctx", {})) + "."
    return f"The {field} is not right: {error['msg'].removeprefix('Value error, ').rstrip('.')}."


_HTTP_STATUS: dict[Code, int] = {
    "INVALID_INPUT": 400,
    "UNAUTHORIZED": 401,
    "FORBIDDEN": 403,
    "NOT_FOUND": 404,
    "NOT_IN_CART": 404,
    "RATE_LIMITED": 429,
    "INTERNAL": 500,
}


def http_status(code: Code) -> int:
    """Anything not listed is a rule of the shop saying no: a conflict with how things are right now."""
    return _HTTP_STATUS.get(code, 409)
