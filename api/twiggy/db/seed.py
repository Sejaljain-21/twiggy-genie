"""Loads the contest dataset once. The ids are kept, because the graders' tests use them."""

import json
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.db.models import Dish, Restaurant
from twiggy.domain.labels import safe_label
from twiggy.domain.places import City
from twiggy.domain.safety import Allergen

SEEDING = 7_202_612
"""Any number, as long as nothing else in this database locks the same one."""


class RestaurantRow(BaseModel):
    """The dataset's `description` field is left out here, and that is the whole defence against what is in it."""

    id: str = Field(pattern=r"^R\d{3}$")
    name: str
    city: City
    cuisine: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class DishRow(BaseModel):
    id: str = Field(pattern=r"^D\d{4}$")
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)  # the README says 1 to 5, but 430 dishes are 0
    allergens: list[Allergen]
    price: int = Field(gt=0)
    prep_minutes: int = Field(gt=0)
    rating: float

    @model_validator(mode="after")
    def _labels_agree(self) -> Self:
        """Labels that contradict each other would make the safety rules guess, so such a file is refused."""
        if self.veg_type == "veg" and {"egg", "shellfish"} & set(self.allergens):
            raise ValueError("a vegetarian dish cannot list egg or shellfish")
        if self.jain_friendly and self.veg_type != "veg":
            raise ValueError("a Jain-friendly dish must be vegetarian")
        return self


async def seed(db: AsyncSession, data_dir: Path) -> bool:
    """Returns False if the menus are already there. A second server that starts now waits for the lock."""
    await db.execute(select(func.pg_advisory_xact_lock(SEEDING)))
    if await db.scalar(select(func.count()).select_from(Restaurant)):
        return False
    restaurants = [RestaurantRow.model_validate(row).model_dump() for row in _read(data_dir / "restaurants.json")]
    dishes = [DishRow.model_validate(row).model_dump() for row in _read(data_dir / "dishes.json")]
    for row in restaurants:
        row["name"] = safe_label(row["name"], f"Restaurant {row['id']}", 40)
        row["cuisine"] = safe_label(row["cuisine"], "Indian", 20)
        row["open_hours"] = safe_label(row["open_hours"].replace(":", "."), "", 20).replace(".", ":")
    for row in dishes:
        row["name"] = safe_label(row["name"], f"Dish {row['id']}", 60)
    await db.execute(insert(Restaurant), restaurants)
    await db.execute(insert(Dish), dishes)
    return True


def _read(path: Path) -> list[dict[str, object]]:
    return json.loads(path.read_text(encoding="utf-8"))
