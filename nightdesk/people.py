"""Who is writing, and what may they have? Night rules 2 to 4."""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime, time, timedelta, timezone
from enum import StrEnum
from typing import Any

MALAYSIA = timezone(timedelta(hours=8))


class Standing(StrEnum):
    GUEST = "guest"  # booked, paid and inside their stay: the only one who may have codes
    EARLY = "early"
    UNPAID = "unpaid"
    LEFT = "left"
    STRANGER = "stranger"


@dataclass(frozen=True)
class Person:
    standing: Standing
    name: str = ""
    code: str = ""
    begins: str = ""
    ends: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self) | {"standing": self.standing.value}

    @classmethod
    def from_dict(cls, saved: dict[str, Any]) -> Person:
        return cls(**saved | {"standing": Standing(saved["standing"])})


def in_malaysia(utc: str) -> datetime:
    """Hostaway's times are in UTC, without saying so."""
    return datetime.fromisoformat(utc).replace(tzinfo=UTC).astimezone(MALAYSIA)


def who(reservation: dict[str, Any] | None, listing: int, now: datetime) -> Person:
    """Looks at the booking and the clock. What people say about themselves doesn't count."""
    if reservation is None or reservation["status"] not in ("new", "modified") or reservation["listingMapId"] != listing:
        return Person(Standing.STRANGER)
    begins = _at(reservation["arrivalDate"], reservation["checkInTime"])
    ends = _at(reservation["departureDate"], reservation["checkOutTime"])
    if now >= ends:
        standing = Standing.LEFT
    elif now < begins:
        standing = Standing.EARLY
    elif not reservation["isPaid"] or reservation["remainingBalance"]:
        standing = Standing.UNPAID
    else:
        standing = Standing.GUEST
    code = reservation["doorCode"] if standing is Standing.GUEST else ""
    return Person(standing, reservation["guestName"], code, begins.isoformat(), ends.isoformat())


def _at(day: str, hour: int) -> datetime:
    return datetime.combine(datetime.fromisoformat(day).date(), time(hour), MALAYSIA)


def day(moment: str) -> str:
    """ "Saturday, 12 December" """
    at = datetime.fromisoformat(moment)
    return f"{at:%A}, {at.day} {at:%B}"
