"""Wording, and what we do about text written by strangers that a language model might read.

We do not try to recognise prompt injections: a detector only knows the attacks its author has seen. Restaurant
descriptions are simply never imported (see db/seed.py). Nothing is lost, because the typed columns already say
everything an honest description says. Names do have to be forwarded, so they are cut to something too short and too
plain to carry an instruction.
"""

import re
import unicodedata


def count(number: int, one: str, many: str | None = None) -> str:
    """count(1, "order") is "1 order", count(2, "dish", "dishes") is "2 dishes"."""
    return f"{number} {one if number == 1 else many or one + 's'}"


def about(cuisine: str, city: str) -> str:
    """The only restaurant description in the system."""
    return f"{cuisine} restaurant in {city}."


def safe_label(raw: str, fallback: str, max_length: int) -> str:
    """One line of plain characters. Drops markup, control characters and invisible Unicode."""
    text = unicodedata.normalize("NFKC", raw)
    kept = "".join(c if unicodedata.category(c)[0] in "LMN" or c in " &'(),./+-" else " " for c in text)
    return re.sub(r"\s+", " ", kept).strip()[:max_length].strip() or fallback
