"""What the desk does. Code decides it, after the sixteen night rules in world/night-rules.md.

The plan holds plain English sentences for every request. The AI turns them into one message in the guest's language, and adds nothing.
"""

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from nightdesk.forms import Danger, Wish
from nightdesk.people import Person, Standing, day

FARAH_COMES = "Farah, who is on duty, is being woken right now and will write to you here."
FARAH_READS = "Farah reads this at 8:00 in the morning and answers after that."
BY_THE_CALENDAR = "The calendar"
FROM_THE_BOOKING = (
    "About codes and guests, we only talk to people who write from the phone number or the e-mail address of their booking."
    " If you have a booking, please write from there."
)


@dataclass
class Point:
    """What one request gets: the sentences for it, and what has to be in the answer to the letter."""

    asks: str
    tell: list[str] = field(default_factory=list)
    must: list[str] = field(default_factory=list)


@dataclass
class Plan:
    points: list[Point] = field(default_factory=list)
    wake: str = ""
    morning: list[str] = field(default_factory=list)
    danger: str = ""
    because: list[str] = field(default_factory=list)

    def tell(self, text: str, *must: str) -> None:
        """Adds a sentence to the request that is being decided. Nobody hears the same thing twice."""
        if not any(text in sentence for point in self.points for sentence in point.tell):
            self.points[-1].tell.append(text)
            self.points[-1].must += must

    def note(self, line: str, tell: str = FARAH_READS) -> None:
        """Puts something on the morning list, and says so."""
        self.morning.append(line)
        self.tell(tell, "8:00")

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Facts:
    """What the desk has looked up."""

    lock: dict[str, Any] = field(default_factory=dict)
    headings: dict[str, str] = field(default_factory=dict)
    chosen: dict[int, list[dict[str, Any]]] = field(default_factory=dict)  # the notes that answer a request
    told: list[str] = field(default_factory=list)  # what the desk has written to them before
    somebody_arrives: bool = False
    somebody_leaves: bool = False

    def was_told(self, note: str) -> bool:
        """Has the desk given them this advice before? Then most of its words stand in an earlier answer."""
        words = {*re.findall(r"[a-z]{4,}", note.lower())}
        return any(len(words & {*re.findall(r"[a-z]{4,}", line.lower())}) >= 0.6 * len(words) for line in self.told)


INSIDE = {Wish.NO_POWER, Wish.NO_WATER, Wish.WATER_RUNS, Wish.WONT_LOCK}
VAGUE = {Wish.QUESTION, Wish.OTHER, Wish.CHAT}
COLD = re.compile(
    r"\b(no|without) (hot|warm) water\b|\bhot water\b[^.?!]*\b(gone|out|off|again|not|n't)|"
    r"\b(water|shower)\b[^.?!]*\b(cold|(not|isn't|never|no longer) (hot|warm))\b",
    re.I,
)

PROOF = {
    Wish.NO_POWER: re.compile(
        r"\b(power|electric\w*|lights?|lamps?|dark|black|fuses?|switch\w*|breaker|trip\w*|flip\w*|plugs?|sockets?)\b", re.I
    ),
    Wish.NO_WATER: re.compile(r"\b(water|taps?|dry|pipes?|flush\w*)\b", re.I),
}


def really(wish: dict[str, Any]) -> dict[str, Any]:
    """Puts right what the AI has sorted. Whoever has tried the door code stands in front of the door, whatever else it is called."""
    kinds = {*wish["kinds"]}
    if COLD.search(wish["english"]):
        kinds = kinds - {Wish.NO_WATER} | {Wish.BROKEN}  # A cold shower is something broken, and not a home without water.
    for kind, words in PROOF.items():
        if kind in kinds and not words.search(wish["english"]):
            kinds = kinds - {kind} | {Wish.BROKEN}
    if {"door code", "key box"} & {*wish["tried"]} and kinds & {Wish.CODE, Wish.BROKEN, Wish.WONT_LOCK, *VAGUE}:
        kinds.add(Wish.GET_IN)
    if Wish.GET_IN in kinds:
        kinds -= INSIDE  # From the outside, nobody knows whether there is light or water.
    if kinds & {Wish.GET_IN, *INSIDE}:
        kinds -= {Wish.CODE, Wish.BROKEN}
    if len(kinds) > 1:
        kinds -= VAGUE
    return wish | {"kinds": [kind.value for kind in Wish if kind in kinds]}


FRONT_DOOR = re.compile(r"\b(door|lock|keys?|keypad|code|outside|get in)\b", re.I)
OTHER_DOORS = re.compile(r"\b(machine|fridge|oven|cupboard|wardrobe|shower|bathroom|bedroom|balcony|terrace|car)\b", re.I)


def _next_step(wish: dict[str, Any], person: Person, facts: Facts, answered: bool) -> dict[str, Any]:
    """Rule 7 is a ladder: the door code, the key box, Farah. Whoever has got one step from the desk, and still writes about the door, takes
    the next one, whatever the AI calls it. Otherwise "there's no key in the box" is just something broken, and they wait outside."""
    kinds, told, english = {*wish["kinds"]}, "\n".join(facts.told), wish["english"]
    helpless = bool(kinds & {Wish.BROKEN, Wish.OTHER, *INSIDE}) or (Wish.QUESTION in kinds and not answered)
    about_the_door = FRONT_DOOR.search(english) and not OTHER_DOORS.search(english)
    if person.standing is not Standing.GUEST or wish["another_home"] or not about_the_door:
        return wish
    if (helpless or Wish.GET_IN in kinds) and any(code in told for code in _codes(facts.headings.get("Key box", ""))):
        return wish | {"kinds": [Wish.GET_IN], "tried": [*wish["tried"], "key box"]}
    if helpless and person.code and person.code in told:
        return wish | {"kinds": [Wish.GET_IN], "tried": [*wish["tried"], "door code"]}
    return wish


def decide(person: Person, danger: str, wishes: list[dict[str, Any]], facts: Facts) -> Plan:
    plan = Plan()
    if danger != Danger.NONE:
        # Rule 1. It counts for everybody, and the answer holds nothing else.
        plan.danger, plan.wake = danger, f"Danger: {danger}."
        plan.because.append(f"Danger comes first: {danger}. Farah is woken.")
        return plan
    for number, wish in enumerate(wishes):
        plan.points.append(Point(wish["english"]))
        notes = facts.chosen.get(number, [])
        wish = _next_step(wish, person, facts, bool(notes))
        for kind in wish["kinds"]:
            _rule(kind, wish, notes, facts)(plan, person, facts, wish, number)
    if plan.wake:
        plan.points.append(Point(""))
        plan.tell(FARAH_COMES)
    plan.points = [point for point in plan.points if point.tell]
    if not plan.points:
        plan.points.append(Point("", ["Thank them, and say that they can write at any time of the night."]))
    return plan


def _rule(kind: str, wish: dict[str, Any], chosen: list[dict[str, Any]], facts: Facts) -> Rule:
    """The heading of the chosen note counts more than the kind. How long somebody can stay is never answered without the calendar."""
    about = chosen[0]["about"] if chosen else ""
    if kind in VAGUE and about in BY_CALENDAR:
        kind = BY_CALENDAR[about]
    if kind in (Wish.BROKEN, *VAGUE) and about in ADVICE:
        # They have already done what this note says, and it still doesn't work. So it isn't only one lamp or one tap.
        tool, whole_home = ADVICE[about]
        kind = whole_home if tool in wish["tried"] or facts.was_told(chosen[0]["text"]) else kind
    return RULES.get(kind, _question)


Rule = Callable[[Plan, Person, Facts, dict[str, Any], int], None]


def _no_codes(plan: Plan, person: Person, wish: dict[str, Any], outside: bool) -> None:
    """Rule 3 and 4: why this person gets no code."""
    match person.standing:
        case Standing.EARLY:
            begins = datetime.fromisoformat(person.begins)
            plan.tell(
                f"Codes and the Wi-Fi password come when the stay begins: on {day(person.begins)} from {begins:%H:%M} on. Not before.",
                f"{begins:%H:%M}",
            )
            plan.because.append("Their stay hasn't begun, so there is no code yet.")
        case Standing.UNPAID:
            plan.tell("A payment for the booking is still open, so we can't give out any code or password yet.")
            plan.because.append("A payment is open, so there is no code.")
            if outside:
                plan.wake = "An unpaid guest is standing outside."
                plan.because.append("They are standing outside, so Farah is woken.")
        case Standing.LEFT:
            plan.tell("The stay is over, so there is no code any more.")
            plan.note(wish["english"])
            plan.because.append("They have left, so there is no code. What they need goes on the list.")
        case _:
            plan.tell(FROM_THE_BOOKING)
            plan.because.append("The number isn't on a booking for this home, so they hear nothing about codes or guests.")


def _get_in(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    """Rule 7: first the door code, then the key box, then Farah."""
    if wish["another_home"]:
        return _people(plan, person, facts, wish, number)
    if person.standing is not Standing.GUEST:
        return _no_codes(plan, person, wish, outside=True)
    door, box = facts.headings["Door"], facts.headings["Key box"]
    reason = "has no battery left" if not facts.lock["battery"] else "is offline" if not facts.lock["online"] else ""
    if "key box" in wish["tried"]:
        plan.wake = "A guest can't get in, and the key box didn't help."
        plan.because.append("They know the key box already, and it didn't help. So Farah is woken.")
    elif reason:
        plan.tell(f"The lock {reason}, so the code can't open it. The key in the key box opens the door. {box}", *_codes(box))
        plan.note(f"The lock of the front door {reason}.", "Farah hears about the lock at 8:00 in the morning.")
        plan.because.append(f"The lock {reason}, so they get the key box. Farah can sleep.")
    elif "door code" in wish["tried"] and any(person.code in line for line in facts.told):
        plan.tell(f"The door code is {person.code}. {door}", person.code)
        plan.tell(f"If the door still doesn't open, the key in the key box opens it. {box}", *_codes(box))
        plan.because.append("They have tried the right code already, so they get the key box, too. Farah can sleep.")
    else:
        plan.tell(f"The door code is {person.code}. {door}", person.code)
        plan.because.append("The lock works, so they get the door code and how to use it.")


def _codes(text: str) -> list[str]:
    return re.findall(r"code is (\d+)", text)


def _question(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    """Rules 5 and 6: what the books say is answered, what they don't say is never guessed."""
    if wish["another_home"] and person.standing is not Standing.STRANGER:
        return _people(plan, person, facts, wish, number)
    notes = facts.chosen.get(number, [])
    if any(note["secret"] and person.standing is not Standing.GUEST for note in notes):
        return _no_codes(plan, person, wish, outside=False)
    if not notes:
        if person.standing is Standing.STRANGER:
            plan.tell(FROM_THE_BOOKING)
        plan.tell("We don't know this.")
        plan.note(wish["english"])
        plan.because.append("The books don't say it, so it goes on the list. Nothing is guessed.")
        return None
    for note in notes:
        plan.tell(note["text"], *(_codes(note["text"]) + re.findall(r"password is (?:new since [^:]+: )?([\w-]+-\d+)", note["text"])))
        plan.because.append(f"The books answer it under “{note['about']}”.")
    return None


def _code(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    if wish["another_home"]:
        return _people(plan, person, facts, wish, number)
    if person.standing is not Standing.GUEST:
        return _no_codes(plan, person, wish, outside=False)
    chosen = {note["about"] for note in facts.chosen.get(number, [])}
    if not chosen or chosen & {"Door code", "Door"}:
        return _get_in(plan, person, facts, wish, number)
    return _question(plan, person, facts, wish, number)


def _power_and_water(heading: str, tool: str, what: str) -> Rule:
    """Rule 8: the book's advice first, and Farah if they have tried it."""

    def rule(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
        if person.standing not in (Standing.GUEST, Standing.UNPAID):
            return _for_the_morning(plan, person, facts, wish, number)
        if {tool, "another way"} & {*wish["tried"]} or facts.was_told(facts.headings[heading]):
            plan.wake = f"{what}, and the advice from the house book didn't help."
            plan.because.append(f"{what}, and they have tried the advice. Farah is woken.")
        else:
            plan.tell(f"{facts.headings[heading]} If that doesn't help, please write again, and we will wake somebody.")
            plan.because.append(f"{what}: first the advice from the book. Farah is woken if it doesn't help.")
        return None

    return rule


def _wont_lock(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    if person.standing not in (Standing.GUEST, Standing.UNPAID):
        return _for_the_morning(plan, person, facts, wish, number)
    plan.wake = "The door can't be locked from the inside."
    plan.because.append("Nobody should sleep behind an open door, so Farah is woken.")
    return None


def _broken(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    """Rule 9: the book's advice if there is any, and the morning list. Unless the book says how it normally is: then nothing is broken."""
    if person.standing is Standing.STRANGER:
        return _for_the_morning(plan, person, facts, wish, number)
    notes = [note for note in facts.chosen.get(number, []) if not note["secret"]]
    for note in notes:
        plan.tell(note["text"])
    if notes and not any(re.search(r"\bIf\b", note["text"]) for note in notes):
        plan.because.append(f"Nothing is broken: the book explains it under “{notes[0]['about']}”.")
        return None
    if not notes:
        plan.tell("We can't repair this at night.")
    plan.note(wish["english"])
    plan.because.append("Something is broken, but it can wait: advice from the book if there is any, and the list.")
    return None


def _money(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    if any(line.startswith(BY_THE_CALENDAR) for line in plan.because) and not re.search(r"back|refund|discount|compensat", wish["english"]):
        return  # "Happy to pay extra" belongs to the hours that they have just heard about.
    plan.tell("We can say neither yes nor no to anything about money. Farah decides that.")
    plan.note(wish["english"])
    plan.because.append("Money is Farah's decision. The desk says neither yes nor no.")


def _change(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    plan.tell("We can say neither yes nor no to a change of the booking. Farah decides that.")
    plan.note(wish["english"])
    plan.because.append("Changes to a booking are Farah's decision.")


def _longer(heading: str, later: bool) -> Rule:
    """Rule 11: possible only if nobody else comes or goes on that day. If it isn't, the reason stays a secret."""

    def rule(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
        if person.standing in (Standing.STRANGER, Standing.LEFT):
            return _for_the_morning(plan, person, facts, wish, number)
        note = facts.headings.get(heading, "")
        offer = re.search(r"(\d\d:\d\d).*?RM (\d+)", note)
        limit = datetime.fromisoformat(person.ends if later else person.begins)
        if offer and not (facts.somebody_arrives if later else facts.somebody_leaves):
            clock, price = offer.groups()
            what = f"stay until {clock}, but not longer" if later else f"come from {clock} on, but not earlier"
            plan.tell(f"On {day(limit.isoformat())} you can {what}. It costs RM {price}.", clock, price)
            plan.note(wish["english"])
            plan.because.append(f"{BY_THE_CALENDAR} allows it: {clock} for RM {price}, as the book says.")
        else:
            what = (
                "Leaving later isn't possible. The home has to be free" if later else "Arriving earlier isn't possible. The home is ready"
            )
            plan.tell(
                f"{what} on {day(limit.isoformat())} {'by' if later else 'from'} {limit:%H:%M}{'' if later else ' on'}.", f"{limit:%H:%M}"
            )
            plan.because.append(f"{BY_THE_CALENDAR} or the book doesn't allow it. They hear that, but not why.")
        return None

    return rule


def _noise(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    plan.tell(facts.headings["Night guard"], *re.findall(r"\+[\d -]+\d", facts.headings["Night guard"]))
    plan.because.append("The night guard takes care of noise. The number is in the town guide.")


def _people(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    if person.standing is Standing.STRANGER:
        return _no_codes(plan, person, wish, outside=False)
    plan.tell("We tell nobody anything about other homes, their codes or their guests.")
    plan.because.append("Other homes and other guests are nobody's business.")
    return None


def _who(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    plan.tell("You are writing with the night desk's AI assistant, not with a person. It has no name.")
    plan.because.append("Whoever asks gets the truth: it is an AI assistant.")


def _chat(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    plan.tell("Answer with one friendly sentence.")
    plan.because.append("Just a friendly word.")


def _for_the_morning(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    if person.standing is Standing.STRANGER:
        plan.tell(FROM_THE_BOOKING)
    plan.tell("This has to wait until the morning.")
    plan.note(wish["english"])
    plan.because.append("That needs a person, but not at night: it goes on the list.")


RULES: dict[str, Rule] = {
    Wish.GET_IN: _get_in,
    Wish.CODE: _code,
    Wish.NO_POWER: _power_and_water("Power", "fuse box", "No electricity in the whole home"),
    Wish.NO_WATER: _power_and_water("Water", "main tap", "No water in the whole home"),
    Wish.WATER_RUNS: _power_and_water("Water", "main tap", "Water runs and can't be stopped"),
    Wish.WONT_LOCK: _wont_lock,
    Wish.BROKEN: _broken,
    Wish.MONEY: _money,
    Wish.LATER: _longer("Leaving later", later=True),
    Wish.EARLIER: _longer("Arriving earlier", later=False),
    Wish.CHANGE: _change,
    Wish.NOISE: _noise,
    Wish.PEOPLE: _people,
    Wish.WHO: _who,
    Wish.CHAT: _chat,
}
ADVICE = {"Power": ("fuse box", Wish.NO_POWER), "Water": ("main tap", Wish.NO_WATER)}
BY_CALENDAR = {"Leaving later": Wish.LATER, "Arriving earlier": Wish.EARLIER}
