"""The invented street: homes, bookings and door locks. A test can have as many copies of it as it needs."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

FOLDER = Path(__file__).parent.parent / "world"


def load(name: str) -> Any:
    return yaml.safe_load((FOLDER / name).read_text("utf-8"))


HOMES = load("homes.yaml")
BOOKINGS: list[dict[str, Any]] = load("bookings.yaml")
MALAYSIA = timezone(timedelta(hours=8))
NIGHT: date = HOMES["night"]


def moment(clock: str) -> datetime:
    """ "02:14" is the night of the story: from 12:00 on it is Friday, before that it is Saturday."""
    at = time.fromisoformat(clock)
    return datetime.combine(NIGHT if at.hour >= 12 else NIGHT + timedelta(days=1), at, MALAYSIA)


def in_utc(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def listing_id(home: int, branch: int = 0) -> int:
    """Copy number 0 of the street has the homes 71001 to 71012, copy number 1 has 71101 to 71112, and so on."""
    return 71000 + 100 * branch + home


def home_of(listing: int) -> tuple[int, int]:
    """The number of the home, and the copy of the street that it stands in."""
    branch, home = divmod(listing - 71000, 100)
    if not (branch >= 0 and 1 <= home <= len(HOMES["homes"])):
        raise KeyError(listing)
    return home, branch


@dataclass
class Lock:
    battery: int = 82
    online: bool = True
    last_seen: str = ""


@dataclass
class Locks:
    """What the doors report. Every lock is fine until a test says something else."""

    changed: dict[int, Lock] = field(default_factory=dict)

    def set(self, listing: int, state: dict[str, Any]) -> None:
        since = moment(state["since"]).isoformat()
        empty = state.get("battery") == 0
        self.changed[listing] = Lock(battery=0 if empty else 82, online=False, last_seen=since)

    def get(self, listing: int) -> Lock:
        home_of(listing)
        return self.changed.get(listing, Lock())
