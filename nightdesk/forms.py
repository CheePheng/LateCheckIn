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
    FAVOUR = "asks us to do something for them"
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


class Verdict(StrEnum):
    """Does the house book help somebody who says that something is wrong?"""

    NORMAL = "it is meant to be like this"
    DONE = "they have already done it"
    TRY = "they can try it"
    LOOK = "somebody has to look at it"


NONE, HOME = "none", "the home"
TRIED = ["door code", "key box"]
AT_THE_DOOR, NOBODY_KNOWS = "in front of the door", "they don't say"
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

DANGER = _form(happens=TEXT, who=TEXT, danger={"type": "string", "enum": list(Danger)})
AHEAD = _form(facts=TEXT, worst=TEXT, danger={"type": "string", "enum": list(Danger)})
LOOK_TWICE = _form(facts=TEXT, why=TEXT, danger={"type": "string", "enum": list(Danger)})
WHERE = _form(says=TEXT, where={"type": "string", "enum": [AT_THE_DOOR, "in the home", "somewhere else", NOBODY_KNOWS]})
READING = _form(
    language={"type": "string", "enum": [*LANGUAGES, "other"]},
    before=TEXT,
    requests={"type": "array", "minItems": 1, "maxItems": 6, "items": _form(quote=TEXT, about=TEXT, english=TEXT)},
)


def one_by_one(sentences: int) -> dict[str, Any]:
    """One line for each sentence. When it was one line for all of them, the AI sometimes stopped after "Hello."."""
    return _form(sentences={"type": "array", "items": TEXT, "minItems": sentences, "maxItems": sentences})


def sorting(requests: int) -> dict[str, Any]:
    """What kind of request is it? One line for each."""
    one = _form(
        kinds={"type": "array", "items": {"type": "string", "enum": list(Wish)}, "minItems": 1, "maxItems": 2},
        tried={"type": "array", "items": {"type": "string", "enum": TRIED}, "maxItems": 2},
        another_home={"type": "boolean"},
    )
    return _form(requests={"type": "array", "items": one, "minItems": requests, "maxItems": requests})


def places(requests: int, headings: list[str]) -> dict[str, Any]:
    """Under which headings of the books would somebody look for the answer?"""
    one = _form(headings={"type": "array", "items": {"type": "string", "enum": headings}, "maxItems": 2})
    return _form(requests={"type": "array", "items": one, "minItems": requests, "maxItems": requests})


def choice(requests: int, headings: list[str], first: str = "looks_for") -> dict[str, Any]:
    """Only notes that were really found can be chosen. The AI calls them by their names: when they had numbers, it mixed up 12-01 and T-12,
    and offered a bakery to somebody whose door didn't close."""
    one = _form(
        **{first: TEXT},
        about={"type": "string", "enum": [HOME, "the town", "either"]},
        heading={"type": "string", "enum": [*headings, NONE]},
        says=TEXT,
        answers={"type": "boolean"},
    )
    return _form(requests={"type": "array", "items": one, "minItems": requests, "maxItems": requests})


COMPARING = _form(
    steps={"type": "array", "maxItems": 4, "items": _form(step=TEXT, they_say=TEXT, tried={"type": "boolean"})},
    verdict={"type": "string", "enum": list(Verdict)},
)
ANSWER = _form(answer=TEXT)


def answers(requests: int) -> dict[str, Any]:
    """One line for every request. So the AI can't forget one of them."""
    return _form(lines={"type": "array", "items": TEXT, "minItems": requests, "maxItems": requests})


def prompt(name: str) -> str:
    """What the AI is told, from the folder prompts/."""
    return (Path(__file__).parent / "prompts" / f"{name}.md").read_text("utf-8").strip()
