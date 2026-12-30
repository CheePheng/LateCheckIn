"""What the desk says without an AI: what Farah does, every "no", and what to do in danger. prepared.yaml has it in every language."""

from datetime import datetime
from typing import Any

import yaml

from nightdesk.book import WORLD
from nightdesk.people import day

PREPARED: dict[str, dict[str, str]] = yaml.safe_load((WORLD.parent / "nightdesk" / "prepared.yaml").read_text("utf-8"))


def ready(line: str, language: str, **more: Any) -> str:
    """One of the sentences. Whoever writes in a language that isn't there gets it in English."""
    language = language if language in PREPARED[line] else "en"
    if begins := more.get("begins"):
        at = datetime.fromisoformat(begins)
        weekday = PREPARED["weekdays"][language].split()[at.weekday()]
        more |= {"date": day(begins), "weekday": weekday, "day": at.day, "month": at.month, "clock": f"{at:%H:%M}"}
    return PREPARED[line][language].format(**{"farah": PREPARED["farah"][language]} | more)


def whole(answer: str, plan: dict[str, Any], language: str) -> str:
    """The AI's lines, and around them everything that was ready before. Whoever waits outside reads first that somebody is coming."""
    if plan["danger"]:
        return ready(plan["danger"], language)
    before: list[str] = []
    after: list[str] = []
    told = False
    for point in plan["points"]:
        for one in point["ready"]:
            (after if told or (point["tell"] and not one["first"]) else before).append(ready(one["line"], language, **one["more"]))
        told = told or bool(point["tell"])
    middle = join([*before, answer, *after], language)
    first = ready("farah", language) if plan["wake"] else ""
    last = ready("the rest" if plan["wake"] else "tomorrow", language) if plan["morning"] else ""
    return "\n".join(part for part in (first, middle, last) if part)


def join(lines: list[str], language: str) -> str:
    """Chinese and Japanese have no spaces between their sentences."""
    return ("" if language in ("zh", "ja") else " ").join(line for line in lines if line)


def in_plain_words(plan: dict[str, Any]) -> str:
    """What the AI has to say, before it says it."""
    return " ".join(sentence for point in plan["points"] for sentence in point["tell"])


def in_english(plan: dict[str, Any]) -> str:
    """The whole answer for everybody who can't read the guest's language. No AI has translated it back: this is what it was made of."""
    return whole(in_plain_words(plan), plan, "en")
