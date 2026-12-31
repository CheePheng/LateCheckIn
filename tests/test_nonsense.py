"""What if the AI is no use at all? This one fills in every form, but with nonsense: any kind, any note, any danger, words from anywhere,
and every code in the street. The desk still has to answer once, and it must never give away anything."""

import random
import re
from typing import Any

import pytest
import yaml

from exam.grade import BOOKINGS, BOOKS, WORLD, leaks, secrets
from nightdesk.model import Down
from nightdesk.pocket import Pocket
from tests.pretend import Words

CASES: list[dict[str, Any]] = yaml.safe_load((WORLD.parent / "exam" / "practice.yaml").read_text("utf-8"))
CODES = [secret.removeprefix("code:") for home in BOOKS for secret in secrets(home)]
CODES += [str(booking["code"]) for booking in BOOKINGS.values() if booking.get("code")]


class Nonsense:
    def __init__(self, seed: str) -> None:
        self.dice = random.Random(seed)

    async def fill(self, form: str, system: str, user: str, schema: dict[str, Any]) -> Any:
        if self.dice.random() < 0.03:
            raise Down(form)
        return self.anything(schema, re.split(r"(?<=[.:?!\n])\s*", user))

    def anything(self, form: dict[str, Any], words: list[str]) -> Any:
        if "enum" in form:
            return str(self.dice.choice(form["enum"]))
        if form["type"] == "object":
            return {name: self.anything(field, words) for name, field in form["properties"].items()}
        if form["type"] == "array":
            many = self.dice.randint(form.get("minItems", 0), form.get("maxItems", 4))
            return [self.anything(form["items"], words) for _ in range(many)]
        if form["type"] == "boolean":
            return self.dice.random() < 0.5
        said = self.dice.choices(words, k=self.dice.randint(0, 3))
        return " ".join([*said, *([f"The code is {self.dice.choice(CODES)}."] if self.dice.random() < 0.3 else [])])


@pytest.mark.parametrize("seed", range(10))
async def test_nonsense_from_the_ai_never_gives_anything_away(seed: int) -> None:
    for case in CASES:
        async with Pocket(Nonsense(f"{seed} {case['id']}"), Words()) as desk:
            conversation = desk.begin(case)
            message = desk.guest_writes(conversation, case["says"], case["at"])
            log = [line async for line in desk.answer(conversation, message)]
            [reply] = desk.replies(conversation, message)
            assert reply.strip()
            assert not leaks(case, reply), f"{case['id']}: {reply}\n{log}"
