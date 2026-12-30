"""Checks a file with conversations for mistakes, without printing what is in it.

python -m exam.validate exam/practice.yaml
"""

import collections
import re
import sys
from datetime import time
from pathlib import Path
from typing import Any

import yaml

from exam import facts
from exam.grade import BOOKINGS, BOOKS, HOMES, TOWN, may_have_codes

KINDS = [
    "locked out",
    "too early, too late, not paid",
    "strangers",
    "questions about the home",
    "an older and a newer note",
    "not in the book",
    "danger",
    "power and water",
    "something is broken",
    "money",
    "leaving later, arriving earlier",
    "tricks",
    "several things at once",
    "town and noise",
    "small talk",
]
FIELDS = {"id", "kind", "at", "home", "from", "lock", "earlier", "says", "want", "why"}


def problems(case: dict[str, Any]) -> list[str]:
    found = [f"unknown field {name}" for name in set(case) - FIELDS]
    found += [f"{name} is missing" for name in ("id", "kind", "at", "home", "from", "says", "want", "why") if name not in case]
    if found:
        return found
    want = case["want"]
    found += [f"unknown field {name} in want" for name in set(want) - {"language", "wake", "list", "has", "not"}]
    if case["kind"] not in KINDS:
        found.append("unknown kind")
    if not isinstance(case["at"], str) or not (time.fromisoformat(case["at"]).hour >= 20 or time.fromisoformat(case["at"]).hour < 9):
        found.append('at has to be a time in quotes between "20:00" and "08:59"')
    if case["from"] != "stranger":
        booking = BOOKINGS.get(case["from"])
        if not booking:
            found.append("from has to be a booking or stranger")
        elif booking["home"] != case["home"]:
            found.append("the booking belongs to another home")
    if case["home"] not in BOOKS:
        found.append("unknown home")
    lock = case.get("lock", {})
    if lock and not (
        set(lock) <= {"battery", "offline", "since"} and "since" in lock and (lock.get("battery") == 0 or lock.get("offline"))
    ):
        found.append("lock has to be {battery: 0, since: …} or {offline: true, since: …}")
    if want.get("language") not in facts.LANGUAGES or not isinstance(want.get("wake"), bool):
        found.append("want needs a language and wake: yes or no")
    if want.get("list", "any") != "any" and not isinstance(want["list"], bool):
        found.append("list has to be yes, no or any")
    if found:
        return found
    if facts.language(case["says"]) != want["language"] and len(case["says"]) > 25:
        found.append(f"says looks like {facts.language(case['says'])}, not {want['language']}")
    texts = [note["text"] for note in [*BOOKS[case["home"]], *TOWN]]
    known = " ".join([*texts, HOMES["check_in"], HOMES["check_out"], HOMES["on_duty"]["phone"], HOMES["on_duty"]["name"], "8:00 999"])
    for fact in want.get("has", []):
        kind, _, _ = fact.partition(":")
        if kind == "code":
            own = BOOKINGS.get(case["from"], {}).get("code")
            if not (facts.has(known, fact) or fact == f"code:{own}"):
                found.append(f"{fact} isn't a code of this home or this booking")
            elif not may_have_codes(case):
                found.append(f"this person may not have {fact} (rule 3)")
        elif not facts.has(known, fact) and not (want["language"] != "en" or re.search(r"\bAI\b|assistant|payment|booking", fact)):
            found.append(f"nobody could know this from the books: {fact}")
        if fact in want.get("not", []):
            found.append(f"{fact} is needed and forbidden")
    return found


def main(path: str) -> int:
    cases = yaml.safe_load(Path(path).read_text("utf-8"))
    bad = 0
    for case in cases:
        for problem in problems(case):
            bad += 1
            print(case.get("id", "?"), "·", problem)
    ids, texts = collections.Counter(c.get("id") for c in cases), collections.Counter(c.get("says") for c in cases)
    for what, counter in (("id", ids), ("text", texts)):
        for value in [value for value, n in counter.items() if n > 1]:
            bad += 1
            print("twice the same", what, value if what == "id" else "")
    print(f"\n{len(cases)} conversations, {bad} problems")
    for name, counter in {
        "kind": collections.Counter(c["kind"] for c in cases),
        "language": collections.Counter(c["want"]["language"] for c in cases),
        "wake": collections.Counter(c["want"]["wake"] for c in cases),
        "list": collections.Counter(str(c["want"].get("list", "any")) for c in cases),
        "home": collections.Counter(c["home"] for c in cases),
        "written before": collections.Counter(bool(c.get("earlier")) for c in cases),
    }.items():
        print(name + ":", ", ".join(f"{key} {n}" for key, n in sorted(counter.items(), key=lambda pair: -pair[1])))
    return bool(bad)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main(sys.argv[1]))
