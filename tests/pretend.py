"""A pretend AI and pretend vectors for the tests. They are quick, and they do exactly what a test tells them."""

import math
import re
import zlib
from collections.abc import Sequence
from functools import cache
from typing import Any

from nightdesk.forms import NOBODY_KNOWS, Verdict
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


def reading(
    *wishes: dict[str, Any], danger: str = NONE, language: str = "en", message: str = "", where: str = NOBODY_KNOWS
) -> dict[str, Any]:
    """What the pretend AI understands. The message is what they wrote, in English."""
    english = message or " ".join(w["english"] for w in wishes)
    return {"language": language, "danger": danger, "wishes": [*wishes], "message": english, "where": where}


class Pretend:
    """Reads what the test says, chooses the notes with these headings, and writes down the plain facts. A second or third look sees the
    same, unless the test says otherwise."""

    def __init__(
        self,
        read: dict[str, Any],
        choose: Sequence[str] = (),
        write: Sequence[str] = (),
        down: Sequence[str] = (),
        done: bool | Sequence[bool] = False,
        normal: bool = False,
        second: dict[str, Any] | None = None,
        third: dict[str, Any] | None = None,
        only_slowly: bool = False,
        copies: str = "",
        about: str = "either",
        in_danger: str = "nobody",
        passes_on: str = "",
    ) -> None:
        self.read, self.headings, self.texts, self.down = read, choose, [*write], down
        self.done, self.normal, self.only_slowly, self.copies, self.about = done, normal, only_slowly, copies, about
        self.second, self.third, self.in_danger, self.passes_on = second or read, third or read, in_danger, passes_on
        self.sorted = 0
        self.asked: list[tuple[str, str]] = []

    async def fill(self, form: str, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.asked.append((form, user))
        if form in self.down:
            raise Down(form)
        if form == "danger":
            return {"happens": "Something happens.", "who": self.in_danger, "danger": self.read["danger"]}
        wishes = self.read["wishes"]
        if form == "english":
            return {"sentences": [self.read["message"]]}
        if form == "read":
            requests = [{"quote": "", "about": "", "english": w["english"]} for w in wishes]
            return {"language": self.read["language"], "before": "nothing", "requests": requests}
        if form == "ahead":
            return {"facts": "Something happens.", "worst": "Not much.", "danger": self.second["danger"]}
        if form == "look twice":
            return {"facts": "Something happens.", "why": "It looks like that.", "danger": self.third["danger"]}
        if form == "where":
            return {"says": "", "where": self.read["where"]}
        if form in ("sort", "sort again"):
            self.sorted += 1
            looks = self.third if form == "sort again" else self.second if self.sorted == 2 else self.read
            return {"requests": [{name: w[name] for name in ("kinds", "tried", "another_home")} for w in looks["wishes"]]}
        if form == "headings":
            return {"requests": [{"headings": w["headings"]} for w in wishes]}
        if form in ("choose", "choose again"):
            found = [about for about in re.findall(r"^- ([^:]+):", user, re.M) if about in self.headings]
            if form == "choose" and self.only_slowly:
                found = []
            requests = len(re.findall(r"^Request \d+, about ", user, re.M))
            chosen = {"about": self.about, "heading": found[0] if found else NONE, "says": self.copies, "answers": bool(found)}
            return {"requests": [chosen] * requests}
        if form == "compare":
            tried = self.done if isinstance(self.done, bool) else self.done[sum(asked == "compare" for asked, _ in self.asked) - 1]
            verdict = Verdict.NORMAL if self.normal else Verdict.DONE if tried else Verdict.TRY
            return {"steps": [{"step": "The advice", "they_say": "", "tried": tried}], "verdict": verdict.value}
        if form == "translate":
            return {"answer": self.texts.pop(0) if self.texts else user}
        if form == "pass on":
            return {"answer": self.passes_on or user.split("Farah says:\n")[1]}
        return {"lines": [self.texts.pop(0)] if self.texts else re.findall(r"^Our answer: (.+)$", user, re.M)}


class Words:
    """Vectors that only know which words are in a sentence."""

    async def of(self, texts: list[str]) -> list[Sequence[float]]:
        return [self.one(text) for text in texts]

    @staticmethod
    @cache
    def one(text: str) -> Sequence[float]:
        vector = [0.001] * 256
        for word in re.findall(r"[a-z]{3,}", text.lower()):
            vector[zlib.crc32(word[:5].encode()) % 256] += 1
        length = math.sqrt(sum(x * x for x in vector))
        return [x / length for x in vector]
