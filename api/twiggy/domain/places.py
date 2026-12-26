"""The six cities, with approximate coordinates. They stand in for a geocoder."""

from dataclasses import dataclass
from typing import Literal, get_args
from zoneinfo import ZoneInfo

City = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
CITIES: tuple[City, ...] = get_args(City)
INDIA = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Place:
    area: str
    lat: float
    lng: float


@dataclass(frozen=True)
class _CityInfo:
    centre: tuple[float, float]
    aliases: frozenset[str]
    areas: tuple[Place, ...]


PLACES: dict[City, _CityInfo] = {
    "Bengaluru": _CityInfo(
        (12.9716, 77.5946),
        frozenset({"bengaluru", "bangalore", "banglore", "blr"}),
        (
            Place("MG Road", 12.9756, 77.6066),
            Place("Indiranagar", 12.9784, 77.6408),
            Place("Koramangala", 12.9352, 77.6245),
            Place("HSR Layout", 12.9116, 77.6389),
            Place("Jayanagar", 12.9250, 77.5938),
            Place("Malleshwaram", 13.0031, 77.5643),
            Place("Hebbal", 13.0358, 77.5970),
        ),
    ),
    "Mumbai": _CityInfo(
        (19.0760, 72.8777),
        frozenset({"mumbai", "bombay", "bom"}),
        (
            Place("Bandra West", 19.0596, 72.8295),
            Place("Andheri East", 19.1136, 72.8697),
            Place("Powai", 19.1176, 72.9060),
            Place("Dadar", 19.0178, 72.8478),
            Place("Lower Parel", 18.9977, 72.8376),
            Place("Ghatkopar", 19.0860, 72.9081),
        ),
    ),
    "Delhi": _CityInfo(
        (28.6139, 77.2090),
        frozenset({"delhi", "new delhi", "delhi ncr", "ncr", "dilli"}),
        (
            Place("Connaught Place", 28.6315, 77.2167),
            Place("Karol Bagh", 28.6514, 77.1907),
            Place("Lajpat Nagar", 28.5677, 77.2433),
            Place("Hauz Khas", 28.5494, 77.2001),
            Place("Laxmi Nagar", 28.6304, 77.2773),
            Place("Rajouri Garden", 28.6415, 77.1209),
        ),
    ),
    "Hyderabad": _CityInfo(
        (17.3850, 78.4867),
        frozenset({"hyderabad", "hyd", "secunderabad"}),
        (
            Place("Banjara Hills", 17.4156, 78.4347),
            Place("Jubilee Hills", 17.4326, 78.4071),
            Place("Secunderabad", 17.4399, 78.4983),
            Place("Ameerpet", 17.4375, 78.4483),
            Place("Himayatnagar", 17.4016, 78.4866),
            Place("Charminar", 17.3616, 78.4747),
        ),
    ),
    "Chennai": _CityInfo(
        (13.0827, 80.2707),
        frozenset({"chennai", "madras"}),
        (
            Place("T. Nagar", 13.0418, 80.2341),
            Place("Mylapore", 13.0368, 80.2676),
            Place("Adyar", 13.0012, 80.2565),
            Place("Anna Nagar", 13.0850, 80.2101),
            Place("Nungambakkam", 13.0569, 80.2425),
            Place("Egmore", 13.0732, 80.2609),
        ),
    ),
    "Pune": _CityInfo(
        (18.5204, 73.8567),
        frozenset({"pune", "poona"}),
        (
            Place("Shivajinagar", 18.5308, 73.8475),
            Place("Koregaon Park", 18.5362, 73.8940),
            Place("Viman Nagar", 18.5679, 73.9143),
            Place("Kothrud", 18.5074, 73.8077),
            Place("Hadapsar", 18.5089, 73.9260),
            Place("Camp", 18.5122, 73.8860),
        ),
    ),
}


def parse_city(written: str) -> City | None:
    name = " ".join(written.lower().split())
    return next((city for city, info in PLACES.items() if name in info.aliases), None)


def locate(city: City, area: str | None = None) -> Place:
    """Where to deliver. Without an area we know, the city's centre."""
    info = PLACES[city]
    wanted = (area or "").strip().lower()
    return next((p for p in info.areas if p.area.lower() == wanted), Place("City centre", *info.centre))
