"""An order's life, simulated.

The whole journey is planned once, when the order is placed, and stored as timestamps. The status is then a pure
function of that plan and the clock: a restart loses nothing, a read never writes, and two servers always agree.
A real dispatch system would write the same timestamps as things happen.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, get_args

Step = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
Status = Step | Literal["CANCELLED"]
STEPS: tuple[Step, ...] = get_args(Step)

CANCEL_WINDOW_SECONDS = 90
"""Real seconds in which an order can be called off, however fast the simulation runs."""

_ACCEPT_SECONDS = 10
_SHORTEST_LEG_SECONDS = 15


@dataclass(frozen=True)
class Journey:
    placed_at: datetime
    accepted_at: datetime
    preparing_at: datetime
    out_for_delivery_at: datetime
    delivered_at: datetime

    def times(self) -> dict[Step, datetime]:
        return dict(
            zip(
                STEPS,
                (self.placed_at, self.accepted_at, self.preparing_at, self.out_for_delivery_at, self.delivered_at),
                strict=True,
            )
        )


def plan_journey(placed_at: datetime, prep_minutes: int, eta_minutes: int, speed: float) -> Journey:
    """At speed 1 the food arrives exactly at the quoted ETA. At speed 10 it arrives ten times sooner."""
    cooked = max(CANCEL_WINDOW_SECONDS + _SHORTEST_LEG_SECONDS, prep_minutes * 60 / speed)
    arrived = max(cooked + _SHORTEST_LEG_SECONDS, eta_minutes * 60 / speed)
    return Journey(
        placed_at=placed_at,
        accepted_at=placed_at + timedelta(seconds=_ACCEPT_SECONDS),
        preparing_at=placed_at + timedelta(seconds=CANCEL_WINDOW_SECONDS),
        out_for_delivery_at=placed_at + timedelta(seconds=cooked),
        delivered_at=placed_at + timedelta(seconds=arrived),
    )


def status_at(journey: Journey, cancelled_at: datetime | None, now: datetime) -> Status:
    if cancelled_at is not None:
        return "CANCELLED"
    reached: Status = "PLACED"
    for step, at in journey.times().items():
        if at <= now:
            reached = step
    return reached


def can_cancel(status: Status) -> bool:
    """Once the kitchen starts, the food exists and the order can no longer be called off."""
    return status in ("PLACED", "ACCEPTED")


def is_final(status: Status) -> bool:
    return status in ("DELIVERED", "CANCELLED")
