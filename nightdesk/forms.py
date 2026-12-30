"""The forms that the AI fills in. A form has fixed fields, so code can work with what comes back."""

from enum import StrEnum
from pathlib import Path
from typing import Any


class Wish(StrEnum):
    """What a guest can want. The AI chooses one for each thing in a message; what follows from it is up to code."""

    GET_IN = "can't get in"
    CODE = "asks for a code or password"
    NO_POWER = "no electricity in the whole home"
    NO_WATER = "no water in the whole home"
    WATER_RUNS = "water runs and can't be stopped"
    WONT_LOCK = "the door can't be locked"
    BROKEN = "something is broken"
    MONEY = "money"
    LATER = "wants to leave later"
    EARLIER = "wants to arrive earlier"
    CHANGE = "another change to the booking"
    NOISE = "noise from outside"
    PEOPLE = "asks about other guests"
    WHO = "asks who is writing"
    QUESTION = "question"
    CHAT = "small talk"
    OTHER = "something else"


class Danger(StrEnum):
    NONE = "none"
    GAS = "smell of gas"
    FIRE = "fire or smoke"
    HURT = "somebody is hurt or suddenly very ill"
    BREAK_IN = "somebody is breaking in"
    ELECTRIC = "water near electricity"


TRIED = ["door code", "key box", "fuse box", "main tap", "another way"]
LANGUAGES = {
    "en": "English",
    "ms": "Malay",
    "zh": "Chinese",
    "de": "German",
    "es": "Spanish",
    "fr": "French",
    "ja": "Japanese",
    "ko": "Korean",
}


def _form(**fields: Any) -> dict[str, Any]:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


TEXT = {"type": "string"}

DANGER = _form(happens=TEXT, danger={"type": "string", "enum": list(Danger)})
READING = _form(
    language={"type": "string", "enum": [*LANGUAGES, "other"]},
    requests={"type": "array", "minItems": 1, "maxItems": 6, "items": _form(quote=TEXT, about=TEXT, english=TEXT)},
)


def sorting(requests: int) -> dict[str, Any]:
    """What kind of request is it? One line for each."""
    one = _form(
        kinds={"type": "array", "items": {"type": "string", "enum": list(Wish)}, "minItems": 1, "maxItems": 2},
        tried={"type": "array", "items": {"type": "string", "enum": TRIED}, "maxItems": 5},
        another_home={"type": "boolean"},
    )
    return _form(requests={"type": "array", "items": one, "minItems": requests, "maxItems": requests})


def choice(ids: list[str]) -> dict[str, Any]:
    """Only notes that were really found can be chosen: the form knows their numbers."""
    return _form(notes={"type": "array", "items": {"enum": ids}, "maxItems": 2})


ANSWER = _form(answer=TEXT)


def answers(requests: int) -> dict[str, Any]:
    """One line for every request. So the AI can't forget one of them."""
    return _form(lines={"type": "array", "items": TEXT, "minItems": requests, "maxItems": requests})


def prompt(name: str) -> str:
    """What the AI is told, from the folder prompts/."""
    return (Path(__file__).parent / "prompts" / f"{name}.md").read_text("utf-8").strip()
