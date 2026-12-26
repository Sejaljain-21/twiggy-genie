"""Delivery time = kitchen time + road time.

Road time is one constant: 3 minutes for each straight-line kilometre, which is a rider doing about 26 km/h on roads
1.3 times longer than the straight line. It leaves out traffic, order size and the time a restaurant takes to accept.
A routing service would take the place of distance_km() and travel_minutes().
"""

import math
from collections.abc import Iterable

MINUTES_PER_KM = 3
_EARTH_RADIUS_KM = 6371


def distance_km(from_lat: float, from_lng: float, to_lat: float, to_lng: float) -> float:
    lat1, lat2 = math.radians(from_lat), math.radians(to_lat)
    half_dlat = (lat2 - lat1) / 2
    half_dlng = math.radians(to_lng - from_lng) / 2
    a = math.sin(half_dlat) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(half_dlng) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def travel_minutes(km: float) -> int:
    return math.ceil(km * MINUTES_PER_KM)


def slowest_prep(prep_minutes: Iterable[int]) -> int:
    """An order leaves the kitchen when its slowest dish is ready."""
    return max(prep_minutes, default=0)
