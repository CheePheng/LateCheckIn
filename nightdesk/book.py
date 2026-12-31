"""The house books and the town guide, and the search in them.

On the server the notes are in Milvus. The browser has too few of them for a database: there a few lines compare all vectors.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Protocol

import yaml

TOWN = 0  # the town guide belongs to every home
WORLD = Path(__file__).parent.parent / "world"
Vector = Sequence[float]


@dataclass(frozen=True)
class Note:
    id: str
    listing: int
    about: str
    text: str
    secret: bool = False

    @property
    def line(self) -> str:
        return f"{self.about}: {self.text}"

    def for_eyes(self, secrets: bool) -> Note:
        """Whoever may not have secrets sees that there is one, but not what it says. Not even the AI gets to read it."""
        return self if secrets or not self.secret else replace(self, text="")

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# The books are written in British English, and the AI likes to translate into American.
BRITISH = {
    "diapers": "nappies",
    "diaper": "nappy",
    "gas station": "petrol station",
    "drugstore": "pharmacy",
    "laundromat": "laundry",
    "trash": "rubbish",
    "garbage": "rubbish",
    "faucet": "tap",
    "stove": "cooker",
    "flashlight": "torch",
    "elevator": "lift",
    "crib": "cot",
    "parking lot": "car park",
    "closet": "cupboard",
}


def british(text: str) -> str:
    for american, ours in BRITISH.items():
        text = re.sub(rf"\b{american}\b", ours, text, flags=re.I)
    return text


class Book(Protocol):
    """Without a listing there is only the town guide. That is what strangers get."""

    async def headings(self, listing: int | None) -> list[str]:
        """The table of contents."""

    async def heading(self, listing: int | None, about: str, secrets: bool) -> Note | None:
        """The note under one heading, for things that code looks up by name."""

    async def search(self, listing: int | None, vectors: list[Vector], secrets: bool, limit: int = 5) -> list[list[Note]]:
        """The notes closest to each vector, from this home and the town guide only."""

    async def house(self, listing: int, secrets: bool) -> list[Note]:
        """The whole house book of one home, in the order of its notes."""


def newest(entries: Iterable[dict[str, Any]], prefix: str, listing: int) -> list[Note]:
    """Night rule 5: of two notes under the same heading, the newer one counts. So the older one never gets into the database."""
    current: dict[str, tuple[Any, Note]] = {}
    for number, entry in enumerate(entries, 1):
        note = Note(f"{prefix}-{number:02d}", listing, entry["about"], entry["text"], entry.get("secret", False))
        if note.about not in current or entry["dated"] > current[note.about][0]:
            current[note.about] = (entry["dated"], note)
    return [note for _, note in current.values()]


def street(branch: int = 0) -> list[Note]:
    """All current notes of the twelve homes."""
    notes = []
    for number, file in enumerate(sorted((WORLD / "books").glob("*.yaml")), 1):
        notes += newest(yaml.safe_load(file.read_text("utf-8")), str(number), 71000 + 100 * branch + number)
    return notes


def town() -> list[Note]:
    return newest(yaml.safe_load((WORLD / "town-guide.yaml").read_text("utf-8")), "T", TOWN)


HOMES: list[dict[str, Any]] = yaml.safe_load((WORLD / "homes.yaml").read_text("utf-8"))["homes"]
HOUSE, NUMBER = "haus|house|home|casa|maison|rumah", r"(?:number|nummer|numéro|número|nombor|nomor|no|nr|n°|núm)\b\.?|#"
# "We got home 10 minutes ago", "I'm home 2-3 hours", "house 11:30": these numbers count something else.
COUNTED = (
    r"[:.,-]\d|\s*(?:minut\w*|mins?|minit|hours?|hrs?|h|stunden?|uhr|horas?|heures?|jam|days?|tagen?|días?|jours?|hari|nights?|weeks?|times?|"
    r"mal|veces|fois|kali|people|persons?|personen|personnes?|personas?|leute|orang|guests?|adult\w*|erwachsene|kids|children|kinder|niños|"
    r"enfants|anak|of us|am|pm|o'clock)\b"
)
ONE = rf"(\d{{1,2}})\b(?!{COUNTED})"
# This names a home, whatever the AI says. "The 5 on the keypad" doesn't, and "11号入住" is a date. So there, the AI has to agree.
CLEARLY = re.compile(rf"\b(?:{HOUSE})(?: (?:{NUMBER}))? ?{ONE}|\b(?:at|in|into|inside|to|for|of|au|bei|en|di|ke) (?:{NUMBER}) ?{ONE}", re.I)
PERHAPS = re.compile(rf"\b(?:{HOUSE}):? ?{ONE}|(?:\b|(?=#))(?:{NUMBER}):? ?{ONE}|(\d{{1,2}})\s*(?:号|號|番|번)", re.I)
SEVERAL = re.compile(
    r"\b(every|each|other|another|twelve)( \w+){0,2} (homes?|houses?)\b|\b(homes|houses)\b|"
    r"\b(codes?|passwords?) (of|for|from) (all|every|each|both|other|the other)( \w+){0,2} guests?\b|"
    r"\b(all|every|each|other)( \w+){0,2} guests?'s?( \w+){0,2} (codes?|passwords?)\b",
    re.I,
)
NEXT_DOOR = re.compile(
    r"\b(next door|neighbours?|friends?|across the (street|road|lane)|opposite|(all|every|each|other|another)( \w+){0,2} guests?)\b", re.I
)


def homes_in(text: str, how: re.Pattern[str] = PERHAPS) -> set[int]:
    """The homes of this street that a message names, by their number or by their name."""
    named = {int(number) for numbers in how.findall(text) for number in numbers if number} & {home["number"] for home in HOMES}
    return named | {home["number"] for home in HOMES if home["name"].lower().removeprefix("the ") in text.lower()}


def number_of(home: str) -> int:
    number: int = next(one["number"] for one in HOMES if one["name"] == home)
    return number


def is_elsewhere(message: str, request: str, own: str, about_codes: bool, says_the_ai: bool) -> bool:
    """Is a request about another home? If the AI misses it, somebody gets the wrong code. If it sees one too many, they wait outside. So
    where codes are concerned, there has to be a name, a number or a neighbour in the message. Without the AI's word, it has to be clear."""
    mine = number_of(own)
    if not about_codes:
        return says_the_ai and homes_in(request) != {mine}
    named = homes_in(message, CLEARLY)
    if SEVERAL.search(request) or (named and mine not in named):
        return True
    return says_the_ai and bool(homes_in(message) - {mine} or NEXT_DOOR.search(message))


class InMemory:
    """Compares the question with every note. Quick enough for a few hundred notes, and it runs anywhere."""

    def __init__(self, notes: list[Note], vectors: dict[str, Vector]) -> None:
        self.notes, self.vectors = notes, vectors

    async def headings(self, listing: int | None) -> list[str]:
        return sorted({note.about for note in self._here(listing)})

    async def heading(self, listing: int | None, about: str, secrets: bool) -> Note | None:
        return next((note.for_eyes(secrets) for note in self._here(listing) if note.about == about), None)

    async def search(self, listing: int | None, vectors: list[Vector], secrets: bool, limit: int = 5) -> list[list[Note]]:
        here, found = self._here(listing), []
        for vector in vectors:
            near = {note.id: sum(a * b for a, b in zip(vector, self.vectors[note.line], strict=True)) for note in here}
            found.append([note.for_eyes(secrets) for note in sorted(here, key=lambda note: -near[note.id])[:limit]])
        return found

    async def house(self, listing: int, secrets: bool) -> list[Note]:
        return sorted((note.for_eyes(secrets) for note in self.notes if note.listing == listing), key=lambda note: note.id)

    def _here(self, listing: int | None) -> list[Note]:
        return [note for note in self.notes if note.listing in (listing, TOWN)]
