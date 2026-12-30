"""A pretend AI and pretend vectors for the tests. They are quick, and they do exactly what a test tells them."""

import math
import re
import zlib
from collections.abc import Sequence
from typing import Any

from nightdesk.forms import Verdict
from nightdesk.model import Down

NONE = "none"


def wish(
    kind: str,
    english: str = "They want something.",
    tried: Sequence[str] = (),
    another_home: bool = False,
    headings: Sequence[str] = (),
) -> dict[str, Any]:
    return {"english": english, "kinds": [kind], "tried": [*tried], "another_home": another_home, "headings": [*headings]}


def reading(*wishes: dict[str, Any], danger: str = NONE, language: str = "en", message: str = "") -> dict[str, Any]:
    """What the pretend AI understands. The message is what they wrote, in English."""
    return {"language": language, "danger": danger, "wishes": [*wishes], "message": message or " ".join(w["english"] for w in wishes)}


class Pretend:
    """Reads what the test says, chooses the notes with these headings, and writes down the plain facts."""

    def __init__(
        self,
        read: dict[str, Any],
        choose: Sequence[str] = (),
        write: Sequence[str] = (),
        down: Sequence[str] = (),
        done: bool = False,
        normal: bool = False,
    ) -> None:
        self.read, self.headings, self.texts, self.down = read, choose, [*write], down
        self.done, self.normal = done, normal
        self.asked: list[tuple[str, str]] = []

    async def fill(self, form: str, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.asked.append((form, user))
        if form in self.down:
            raise Down(form)
        if form == "danger":
            return {"happens": "Something happens.", "who": "nobody", "danger": self.read["danger"]}
        wishes = self.read["wishes"]
        if form == "english":
            return {"sentences": [self.read["message"]]}
        if form == "read":
            requests = [{"quote": "", "about": "", "english": w["english"]} for w in wishes]
            return {"language": self.read["language"], "before": "nothing", "requests": requests}
        if form == "sort":
            return {"requests": [{name: w[name] for name in ("kinds", "tried", "another_home")} for w in wishes]}
        if form == "headings":
            return {"requests": [{"headings": w["headings"]} for w in wishes]}
        if form == "choose":
            notes = [n for n, about in re.findall(r"^(\S+) \| ([^:]+):", user, re.M) if about in self.headings]
            requests = len(re.findall(r"^Request \d+, about ", user, re.M))
            return {"requests": [{"looks_for": "", "note": notes[0] if notes else "none"}] * requests}
        if form == "compare":
            verdict = Verdict.NORMAL if self.normal else Verdict.DONE if self.done else Verdict.TRY
            return {"tried": "", "advice": "", "verdict": verdict.value}
        if form == "translate":
            return {"answer": self.texts.pop(0) if self.texts else user}
        if form == "pass on":
            return {"answer": user.split("Farah says:\n")[1]}
        return {"lines": [self.texts.pop(0)] if self.texts else re.findall(r"^Our answer: (.+)$", user, re.M)}


class Words:
    """Vectors that only know which words are in a sentence."""

    async def of(self, texts: list[str]) -> list[Sequence[float]]:
        return [self.one(text) for text in texts]

    @staticmethod
    def one(text: str) -> list[float]:
        vector = [0.001] * 256
        for word in re.findall(r"[a-z]{3,}", text.lower()):
            vector[zlib.crc32(word[:5].encode()) % 256] += 1
        length = math.sqrt(sum(x * x for x in vector))
        return [x / length for x in vector]
