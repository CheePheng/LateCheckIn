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
BEFORE = "number|no|nr|nummer|numéro|n°|número|núm|nombor|nomor|rumah|haus|house|home|casa|maison|#"
NUMBERS = rf"(?:{BEFORE})[.:]?\s*(\d{{1,2}})\b|(\d{{1,2}})\s*(?:号|號|番|번)"
SEVERAL = re.compile(r"\b(all|every|each|other|another|both|twelve)\b[^.?!]*\b(homes?|houses?|guests?)\b|\b(homes|houses)\b", re.I)


NEXT_DOOR = re.compile(r"\b(next door|neighbours?|friends?|across the (street|road|lane)|opposite)\b", re.I)


def homes_in(text: str) -> set[int]:
    """The homes of this street that a message names, by their number or by their name."""
    named = {int(before or after) for before, after in re.findall(NUMBERS, text.lower())} & {home["number"] for home in HOMES}
    return named | {home["number"] for home in HOMES if home["name"].lower().removeprefix("the ") in text.lower()}


def number_of(home: str) -> int:
    number: int = next(one["number"] for one in HOMES if one["name"] == home)
    return number


def is_elsewhere(message: str, request: str, own: str, about_codes: bool, says_the_ai: bool) -> bool:
    """Is a request about another home? If the AI misses it, somebody gets the wrong code. If it sees one too many, they wait outside. So
    where codes are concerned, there has to be a name, a number or a neighbour in the message."""
    mine = number_of(own)
    named = homes_in(message)
    if about_codes:
        return bool(
            SEVERAL.search(request) or (named and mine not in named) or (says_the_ai and (named - {mine} or NEXT_DOOR.search(message)))
        )
    return says_the_ai and homes_in(request) != {mine}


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

    def _here(self, listing: int | None) -> list[Note]:
        return [note for note in self.notes if note.listing in (listing, TOWN)]
