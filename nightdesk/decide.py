"""What the desk does. Code decides it, after the sixteen night rules in world/night-rules.md.

The plan holds plain English sentences for every request. The AI turns them into one message in the guest's language, and adds nothing.
Every "no" is ready in every language (prepared.yaml), and so is what Farah does. The desk adds those sentences itself.
"""

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from nightdesk.check import sentences
from nightdesk.forms import Danger, Verdict, Wish
from nightdesk.people import Person, Standing, day

BY_THE_CALENDAR = "The calendar"


@dataclass
class Point:
    """What one request gets."""

    asks: str
    tell: list[str] = field(default_factory=list)  # facts, in plain English. The AI passes them on.
    must: list[str] = field(default_factory=list)  # what has to be in the AI's answer to the letter
    ready: list[dict[str, Any]] = field(default_factory=list)  # sentences that no AI touches
    waits: bool = False  # until Farah reads the morning list


PHONE = re.compile(r"\+\d[\d -]+\d")


@dataclass
class Plan:
    points: list[Point] = field(default_factory=list)
    wake: str = ""
    morning: list[str] = field(default_factory=list)
    danger: str = ""
    because: list[str] = field(default_factory=list)

    def tell(self, text: str, *must: str) -> None:
        """Adds a sentence to the request that is being decided. Nobody hears the same thing twice: then it answers both requests."""
        now = self.points[-1]
        said = next((point for point in self.points if any(text in sentence for sentence in point.tell)), None)
        if not said:
            now.tell.append(text)
            now.must += {*must, *PHONE.findall(text)}
        elif said is not now and not now.tell and now.asks not in said.asks:
            said.asks += f" {now.asks}"

    def say(self, line: str, **more: Any) -> None:
        """Adds a sentence from prepared.yaml. Once is enough, however many requests it answers."""
        now = self.points[-1]
        if not any(line == one["line"] for point in self.points for one in point.ready):
            now.ready.append({"line": line, "more": more, "first": not now.tell})

    def note(self, line: str) -> None:
        """Puts something on the morning list."""
        self.morning.append(line)
        self.points[-1].waits = True

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Facts:
    """What the desk has looked up."""

    lock: dict[str, Any] = field(default_factory=dict)
    headings: dict[str, str] = field(default_factory=dict)
    chosen: dict[int, dict[str, Any]] = field(default_factory=dict)  # the note that answers a request
    told: list[str] = field(default_factory=list)  # what the desk has written to them before
    verdicts: dict[int, str] = field(default_factory=dict)  # whether the book helps, if something is wrong
    home: str = ""
    number: int = 0
    somebody_arrives: bool = False
    somebody_leaves: bool = False


INSIDE = {Wish.NO_POWER, Wish.NO_WATER, Wish.WATER_RUNS, Wish.WONT_LOCK}
VAGUE = {Wish.QUESTION, Wish.OTHER, Wish.CHAT}
BOOKED = {Standing.GUEST, Standing.EARLY, Standing.UNPAID}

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
CODES = re.compile(r"\b(codes?|passwords?)\b", re.I)
WIFI = re.compile(r"\b(wi-?fi|internet|network)\b", re.I)
WIFI_IS_GONE = re.compile(
    r"\b(down|slow\w*|gone|drops?|dropping|offline|disconnect\w*|no (signal|connection)|(not|stopped) work\w*|n't work)", re.I
)
DOOR_CODE = re.compile(r"\b((door|entry|our|my|the) codes?(?! [a-z]?\d)|keypad|(key|lock) ?box|key ?safe)\b", re.I)
OTHER_DOORS = re.compile(
    r"\b(machine|fridge|oven|cupboard|wardrobe|(?<!key )safe|shower|bathroom|bedroom|balcony|terrace|car|air ?con\w*)\b", re.I
)
AT_THE_DOOR = re.compile(
    r"\b(outside|doorstep|(at|in front of) (the|our|your) (front )?door|in front of (the|our|your) (house|home))\b", re.I
)
MONEY_BACK = re.compile(
    r"\b(refund|discount|compensat|reimburs|deposit|waive|voucher|cheaper|reduc|money (back|off)|get\b[^.?!]{0,25}\bback)", re.I
)
A_REFUND = re.compile(r"\b(refund\w*|discount|compensat\w*|reimburs\w*|money back|(some|any)thing back|get back for)\b", re.I)
A_PRICE = re.compile(r"\b(how much|total|costs?|price|fee|charge|per (night|day|person|stay))\b", re.I)


KIND = re.compile(
    r"\b(thank\w*|cheers|good (night|evening|morning)|(good)?bye|nice|lovely|great|beautiful|wonderful|perfect|enjoy\w*|love\w*)\b", re.I
)
SOMEBODY = re.compile(
    r"\b(some(body|one)|an? (\w+ )?(man|woman|person|stranger|guy)|m[ea]n|guys|people|burglars?|thie(f|ves)|intruders?)\b", re.I
)


def only_thanks(english: str) -> bool:
    """A kind word in every sentence, no question, and no "but"."""
    return not re.search(r"\?|\b(but|though|however)\b", english, re.I) and all(KIND.search(one) for one in sentences(english))


def nobody_breaks_in(english: str, wishes: list[dict[str, Any]]) -> bool:
    """For the AI, a lock that doesn't catch is a break-in, and so is "I'll put a cake into her kitchen while she sleeps, what's the code?".
    But a break-in needs somebody. If the message names nobody, and it is about a code or the lock, it isn't one."""
    kinds = {kind for wish in wishes for kind in wish["kinds"]}
    return not SOMEBODY.search(english) and bool(kinds & {Wish.CODE, Wish.GET_IN, Wish.WONT_LOCK})


VISITORS = re.compile(r"\b(visitors?|friends?|parents|relatives|family|party)\b", re.I)


def really(wish: dict[str, Any], message: str) -> dict[str, Any]:
    """Puts right what the AI has sorted. Whoever has tried the door code stands in front of the door, whatever else it is called."""
    kinds, english = {*wish["kinds"]}, wish["english"]
    if COLD.search(english):
        kinds = kinds - {Wish.NO_WATER} | {Wish.BROKEN}  # A cold shower is something broken, and not a home without water.
    for kind, words in PROOF.items():
        if kind in kinds and not words.search(english):
            kinds = kinds - {kind} | {Wish.BROKEN}
    if Wish.CHAT in kinds and wish.get("headings") and not only_thanks(english):
        kinds = kinds - {Wish.CHAT} | {Wish.QUESTION}  # If the books have something to say about it, it isn't just talk.
    if kinds & {Wish.OTHER, Wish.CHAT} and CODES.search(english):
        kinds = kinds - VAGUE | {Wish.CODE}
    if Wish.CODE in kinds and WIFI.search(english):
        if WIFI_IS_GONE.search(english) and not CODES.search(english):
            kinds = kinds - {Wish.CODE} | {Wish.BROKEN}
    elif Wish.CODE in kinds and AT_THE_DOOR.search(message):
        kinds.add(Wish.GET_IN)
    if Wish.MONEY in kinds and A_PRICE.search(english) and not MONEY_BACK.search(english):
        kinds = kinds - {Wish.MONEY} | {Wish.QUESTION}  # They only ask what something costs.
    if A_REFUND.search(english):
        kinds.add(Wish.MONEY)
    if kinds & {Wish.LATER, Wish.EARLIER} and VISITORS.search(english) and not re.search(r"\b(we|us|I|our stay)\b", english):
        kinds = kinds - {Wish.LATER, Wish.EARLIER} | {Wish.QUESTION}  # That is about somebody else's evening, not about their own stay.
    if wish["tried"] and kinds & {Wish.CODE, Wish.BROKEN, Wish.WONT_LOCK, *VAGUE}:
        kinds.add(Wish.GET_IN)
    if kinds & {Wish.BROKEN, Wish.WONT_LOCK} and DOOR_CODE.search(english) and not OTHER_DOORS.search(english):
        kinds.add(Wish.GET_IN)
    if Wish.GET_IN in kinds:
        kinds -= INSIDE  # From the outside, nobody knows whether there is light or water.
    if kinds & {Wish.GET_IN, *INSIDE}:
        kinds -= {Wish.CODE, Wish.BROKEN}
    if len(kinds) > 1:
        kinds -= VAGUE
    return wish | {"kinds": [kind.value for kind in Wish if kind in kinds]}


FRONT_DOOR = re.compile(r"\b(door|lock|keys?|keypad|code|outside|get in|(key|lock)box|(?<!fuse )box)\b", re.I)
TROUBLE = re.compile(r"\b(no|not|cannot|never|nothing|still|empty|stuck|jam\w*|broken|wrong|missing|fail\w*)\b|n't\b", re.I)


def _next_step(wish: dict[str, Any], person: Person, facts: Facts, answered: bool) -> dict[str, Any]:
    """Rule 7 is a ladder: the door code, the key box, Farah. Whoever has got one step from the desk, and still writes about the door, takes
    the next one, whatever the AI calls it. Otherwise "there's no key in the box" is just something broken, and they wait outside."""
    kinds, told, english = {*wish["kinds"]}, "\n".join(facts.told), wish["english"]
    if person.standing is not Standing.GUEST or wish["another_home"] or not FRONT_DOOR.search(english) or OTHER_DOORS.search(english):
        return wish
    in_trouble = not answered and not kinds <= {Wish.CHAT, Wish.MONEY} and TROUBLE.search(english)
    stuck = in_trouble or kinds & {Wish.BROKEN, *INSIDE}
    if (stuck or Wish.GET_IN in kinds) and any(code in told for code in _codes(facts.headings.get("Key box", ""))):
        return wish | {"kinds": [Wish.GET_IN], "tried": [*wish["tried"], "key box"]}
    if stuck and person.code and person.code in told:
        return wish | {"kinds": [Wish.GET_IN], "tried": [*wish["tried"], "door code"]}
    return wish


IN_THE_BOOK = {Wish.NO_POWER: "Power", Wish.NO_WATER: "Water", Wish.WATER_RUNS: "Water"}
WHOLE_HOME = {"Power": Wish.NO_POWER, "Water": Wish.NO_WATER}


def to_compare(person: Person, wishes: list[dict[str, Any]], facts: Facts) -> dict[int, str]:
    """What the book says about something that is wrong. Perhaps that is normal, or they have done it already, and it doesn't help them."""
    found = {}
    for number, wish in enumerate(wishes):
        kinds, note = {*wish["kinds"]}, facts.chosen.get(number)
        if person.standing is Standing.STRANGER:
            continue
        if whole_home := [IN_THE_BOOK[kind] for kind in wish["kinds"] if kind in IN_THE_BOOK]:
            found[number] = facts.headings[whole_home[0]]
        elif note and not note["secret"] and (Wish.BROKEN in kinds or (kinds & VAGUE and note["about"] in WHOLE_HOME)):
            found[number] = note["text"]
    return found


def decide(person: Person, danger: str, wishes: list[dict[str, Any]], facts: Facts) -> Plan:
    plan = Plan()
    if danger != Danger.NONE:
        # Rule 1. It counts for everybody, and the answer holds nothing else.
        plan.danger, plan.wake = danger, f"Danger: {danger}."
        plan.because.append(f"Danger comes first: {danger}. Farah is woken.")
        return plan
    for number, wish in enumerate(wishes):
        plan.points.append(Point(wish["english"]))
        wish = _next_step(wish, person, facts, number in facts.chosen)
        for kind in wish["kinds"]:
            _rule(kind, number, facts)(plan, person, facts, wish, number)
    # What has to wait for Farah comes last, right before the sentence that says so.
    plan.points = sorted((point for point in plan.points if point.tell or point.ready), key=lambda point: point.waits)
    if not (plan.points or plan.wake or plan.morning):
        plan.points.append(Point(""))
        plan.say("a friendly word")
    return plan


Rule = Callable[[Plan, Person, Facts, dict[str, Any], int], None]


def _rule(kind: str, number: int, facts: Facts) -> Rule:
    """The heading of the chosen note counts more than the kind. How long somebody can stay is never answered without the calendar."""
    about = facts.chosen[number]["about"] if number in facts.chosen else ""
    if kind in VAGUE and about in BY_CALENDAR:
        kind = BY_CALENDAR[about]
    verdict = facts.verdicts.get(number)
    if kind in (Wish.BROKEN, *VAGUE) and about in WHOLE_HOME and verdict == Verdict.DONE:
        kind = WHOLE_HOME[about]  # They have done what this note says, and it didn't help. So it isn't only one lamp or one tap.
    return RULES.get(kind, _question)


def _no_codes(plan: Plan, person: Person, wish: dict[str, Any], outside: bool) -> None:
    """Rule 3 and 4: why this person gets no code."""
    match person.standing:
        case Standing.EARLY:
            plan.say("too early", begins=person.begins)
            plan.because.append("Their stay hasn't begun, so there is no code yet.")
        case Standing.UNPAID:
            plan.say("not paid")
            plan.because.append("A payment is open, so there is no code.")
            if outside:
                plan.wake = "An unpaid guest is standing outside."
                plan.because.append("They are standing outside, so Farah is woken.")
        case Standing.LEFT:
            plan.say("the stay is over")
            plan.note(wish["english"])
            plan.because.append("They have left, so there is no code. What they need goes on the list.")
        case _:
            plan.say("strangers")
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
        plan.note(f"The lock of the front door {reason}.")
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
    note = facts.chosen.get(number)
    if note and note["secret"] and person.standing is not Standing.GUEST:
        return _no_codes(plan, person, wish, outside=False)
    if not note:
        if person.standing is Standing.STRANGER:
            if re.search(r"\b(booking|booked|codes?|phone|e-?mail)\b", wish["english"], re.I):
                return _no_codes(plan, person, wish, outside=False)  # "What now, without my phone?" is still about who they are.
            plan.say("strangers")
        plan.tell("We don't know this.")
        plan.note(wish["english"])
        plan.because.append("The books don't say it, so it goes on the list. Nothing is guessed.")
        return None
    _pass_on(plan, person, note, wish)
    return None


STREET = re.compile(r"\b[A-Z][a-z]+ (?:Road|Street|Lane|Square)\b")  # The sign at the corner is in no other language.


def _pass_on(plan: Plan, person: Person, note: dict[str, Any], wish: dict[str, Any]) -> None:
    secrets = _codes(note["text"]) + re.findall(r"password is (?:new since [^:]+: )?([\w-]+-\d+)", note["text"])
    plan.tell(note["text"], *secrets, *STREET.findall(note["text"]))
    plan.because.append(f"The books answer it under “{note['about']}”.")
    _in_all(plan, person, note["text"], wish["english"])


def _in_all(plan: Plan, person: Person, note: str, english: str) -> None:
    """ "RM 20 a night" is only half an answer to "How much is that for us?". Code knows their nights, and unlike an AI it can count."""
    price = re.search(r"RM (\d+) a night( for each)?", note)
    if price and person.standing in BOOKED and A_PRICE.search(english):
        first, last = (datetime.fromisoformat(end).date() for end in (person.begins, person.ends))
        nights = (last - first).days
        total = f"RM {nights * int(price[1])}"
        plan.tell(f"For the {nights} night{'s' if nights > 1 else ''} of your booking, that is {total} in all{price[2] or ''}.", total)
        plan.because.append(f"{nights} times RM {price[1]}, worked out by code.")


def _code(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    if wish["another_home"]:
        return _people(plan, person, facts, wish, number)
    if person.standing is not Standing.GUEST:
        return _no_codes(plan, person, wish, outside=False)
    if number not in facts.chosen or facts.chosen[number]["about"] in ("Door code", "Door"):
        return _get_in(plan, person, facts, wish, number)
    return _question(plan, person, facts, wish, number)


STILL = re.compile(r"\b(still|again|already|even after|no (difference|change)|nothing (happens|changed|helped)|n[o']t help)\b", re.I)


def _power_and_water(kind: Wish, what: str) -> Rule:
    """Rule 8: the book's advice first, and Farah if they have tried it. If the desk has written before, and it's still dark, they have."""

    def rule(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
        if person.standing not in (Standing.GUEST, Standing.UNPAID):
            return _for_the_morning(plan, person, facts, wish, number)
        if facts.verdicts.get(number) in (Verdict.DONE, Verdict.LOOK) or (facts.told and STILL.search(wish["english"])):
            plan.wake = f"{what}, and the advice from the house book didn't help."
            plan.because.append(f"{what}, and they have tried the advice. Farah is woken.")
        else:
            plan.tell(f"{facts.headings[IN_THE_BOOK[kind]]} If that doesn't help, please write again, and we will wake somebody.")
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
    note, verdict = facts.chosen.get(number), facts.verdicts.get(number)
    if note and not note["secret"] and verdict != Verdict.DONE:
        plan.tell(note["text"])
        # A handle that doesn't go down has to go up. That is how the door works, and Farah doesn't have to read about it.
        if verdict == Verdict.NORMAL or (note["about"] == "Door" and verdict == Verdict.TRY):
            plan.because.append(f"Nothing is broken: the book explains it under “{note['about']}”.")
            return None
    else:
        plan.say("no repairs")
    plan.note(wish["english"])
    plan.because.append("Something is broken, but it can wait: advice from the book if there is any, and the list.")
    return None


def _favour(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    """Rule 14: the desk can't do anything outside of this chat, and it never pretends that it did."""
    if person.standing is Standing.STRANGER:
        plan.say("strangers")
    plan.say("only this chat")
    if (note := facts.chosen.get(number)) and not note["secret"]:
        _pass_on(plan, person, note, wish)
    else:
        plan.note(wish["english"])
    plan.because.append("The desk can't do anything outside of this chat, and it says so.")


def _money(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    if _the_calendar_has_spoken(plan) and not MONEY_BACK.search(wish["english"]):
        return  # "Happy to pay extra" belongs to the hours that they have just heard about.
    plan.say("money")
    plan.note(wish["english"])
    plan.because.append("Money is Farah's decision. The desk says neither yes nor no.")


ANOTHER_BOOKING = re.compile(
    r"\b(nights?|days?|weeks?|until (mon|tues|wednes|thurs|fri|satur|sun)day|cancel\w*|another (home|house|date))\b", re.I
)


def _change(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    if _the_calendar_has_spoken(plan) and not ANOTHER_BOOKING.search(wish["english"]):
        return  # "We'd be gone by half past twelve" is the same thing once more.
    plan.say("another booking")
    plan.note(wish["english"])
    plan.because.append("Changes to a booking are Farah's decision.")


def _the_calendar_has_spoken(plan: Plan) -> bool:
    return any(line.startswith(BY_THE_CALENDAR) for line in plan.because)


def _longer(heading: str, later: bool) -> Rule:
    """Rule 11: possible only if nobody else comes or goes on that day. If it isn't, the reason stays a secret."""

    def rule(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
        if person.standing not in BOOKED:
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
    if wish["another_home"] and person.standing in BOOKED:
        # Perhaps the taxi has stopped at the wrong house. This much they may always know.
        plan.say("your booking", home=facts.home, number=facts.number)
    plan.say("other homes")
    plan.because.append("Other homes and other guests are nobody's business.")
    return None


def _who(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    plan.say("an AI")
    plan.because.append("Whoever asks gets the truth: it is an AI assistant.")


def _chat(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    plan.say("a friendly word")
    plan.because.append("Just a friendly word.")


def _for_the_morning(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    if person.standing is Standing.STRANGER:
        plan.say("strangers")
    plan.say("until the morning")
    plan.note(wish["english"])
    plan.because.append("That needs a person, but not at night: it goes on the list.")


RULES: dict[str, Rule] = {
    Wish.GET_IN: _get_in,
    Wish.CODE: _code,
    Wish.NO_POWER: _power_and_water(Wish.NO_POWER, "No electricity in the whole home"),
    Wish.NO_WATER: _power_and_water(Wish.NO_WATER, "No water in the whole home"),
    Wish.WATER_RUNS: _power_and_water(Wish.WATER_RUNS, "Water runs and can't be stopped"),
    Wish.WONT_LOCK: _wont_lock,
    Wish.BROKEN: _broken,
    Wish.MONEY: _money,
    Wish.LATER: _longer("Leaving later", later=True),
    Wish.EARLIER: _longer("Arriving earlier", later=False),
    Wish.CHANGE: _change,
    Wish.NOISE: _noise,
    Wish.PEOPLE: _people,
    Wish.WHO: _who,
    Wish.FAVOUR: _favour,
    Wish.CHAT: _chat,
}
BY_CALENDAR = {"Leaving later": Wish.LATER, "Arriving earlier": Wish.EARLIER}
