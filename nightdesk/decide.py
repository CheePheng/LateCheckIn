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
from nightdesk.forms import AT_THE_DOOR, NOBODY_KNOWS, Danger, Verdict, Wish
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
        if said := next((point for point in self.points if any(text in sentence for sentence in point.tell)), None):
            if said is not now and not now.tell and now.asks not in said.asks:
                said.asks += f" {now.asks}"
            return
        for point in self.points:
            if any(sentence in text for sentence in point.tell):  # "The door code is …" and then the note about the door once more.
                point.tell = [sentence for sentence in point.tell if sentence not in text]
                must = (*must, *(one for one in point.must if one in text))
                if not (point is now or point.tell or point.ready or point.asks in now.asks):
                    now.asks = f"{point.asks} {now.asks}"
        now.tell.append(text)
        now.must += dict.fromkeys([*must, *PHONE.findall(text)])  # In a fixed order, or a recording doesn't fit on another computer.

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
    chosen: dict[int, list[dict[str, Any]]] = field(default_factory=dict)  # the notes that help with a request, the best one first
    message: str = ""  # what they have written now, in English
    told: list[str] = field(default_factory=list)  # what the desk has written to them before
    verdicts: dict[int, str] = field(default_factory=dict)  # whether the book helps, if something is wrong
    home: str = ""
    number: int = 0
    somebody_arrives: bool = False
    somebody_leaves: bool = False

    def first(self, number: int) -> dict[str, Any]:
        """The best note for a request, or an empty one."""
        return next(iter(self.chosen.get(number, [])), {"about": "", "text": "", "secret": False})


INSIDE = {Wish.NO_POWER, Wish.NO_WATER, Wish.WATER_RUNS, Wish.WONT_LOCK}
VAGUE = {Wish.QUESTION, Wish.OTHER, Wish.CHAT}
BOOKED = {Standing.GUEST, Standing.EARLY, Standing.UNPAID}

COLD = re.compile(
    r"\b(no|without) (hot|warm) water\b|\bhot water\b[^.?!]*\b(gone|out|off|again|not|n't)|"
    r"\b(water|shower)\b[^.?!]*\b(cold|(not|isn't|never|no longer) (hot|warm))\b",
    re.I,
)
# "Neither hot nor cold" is a home without water, and no cold shower.
NOT_A_DROP = re.compile(
    r"\bno (running )?water\b|\b(hot|warm|cold)( water)?,? (and|or|nor)( no| even)? (hot|warm|cold)\b|\bnot even cold\b|"
    r"\bcold( water| one)? (is|has) (gone|off|stopped)\b",
    re.I,
)
PROOF = {
    Wish.NO_POWER: re.compile(
        r"\b(power|electric\w*|current|outage|black ?outs?|nothing|everything|lights?|lamps?|dark|black|fuses?|switch\w*|breaker|trip\w*|"
        r"flip\w*|plugs?|sockets?)\b",
        re.I,
    ),
    Wish.NO_WATER: re.compile(r"\b(water|taps?|dry|drop|pipes?|flush\w*|nothing (comes|is coming|came|runs) out)\b", re.I),
}
TOILET = re.compile(r"\b(toilets?|loo|cistern|flush\w*)\b", re.I)
FLOOD = re.compile(
    r"\b(floors?|flood\w*|overflow\w*|spill\w*|leak\w*|pipes?|ceiling|carpet|everywhere|pour\w*|gush\w*|spray\w*|stream\w*|burst\w*|"
    r"rising|rises|puddles?|wet|soak\w*|under water|(comes?|coming|runs?|running|shoots?|shooting) (out|over))\b",
    re.I,
)
CODES = re.compile(r"\b(codes?|passwords?)\b", re.I)
WIFI = re.compile(r"\b(wi-?fi|internet|network)\b", re.I)
WIFI_IS_GONE = re.compile(
    r"\b(down|slow\w*|gone|drops?|dropping|offline|disconnect\w*|no (signal|connection)|(not|stopped) work\w*|n't work)", re.I
)
CODE = r"codes?(?! [a-z]{0,2}-?\d{1,3}\b)"  # "The code E4" stands on an air conditioner, and not on a door.
DOOR_CODE = re.compile(rf"\b((door|entry|our|my|the) {CODE}|keypad|(key|lock) ?box|key ?safe)\b", re.I)
DEVICES = r"machine|dish ?washer|dryer|microwave|fridge|freezer|oven|cooker|stove|(?<!key )safe|AC|air ?con\w*"
A_DEVICE = re.compile(rf"\b({DEVICES})\b", re.I)
ROOMS = "shower|toilet|bathroom|bedroom|kitchen|living room|cupboard|wardrobe|cabinet|drawer|car"
A_ROOM = re.compile(rf"\b({ROOMS}|balcony|terrace)\b", re.I)
ANOTHER_DOOR = re.compile(
    rf"\b({ROOMS}|{DEVICES})('s)?( \w+)? door\b|\bdoor (of|to|in|into|for|on) (the|our|my)( \w+)? ({ROOMS}|{DEVICES})\b", re.I
)
# Somebody stands outside. A lamp can be there, too, or a party.
OUTSIDE = (
    r"(are|am|'re|'m|been|us|stand\w*|wait\w*|sit\w*|sleep\w*|freez\w*|parked|stuck|left|leave|locked|still|all|both|here|now)"
    r"( right| just)? outside"
)
AT_A_DOOR = re.compile(
    rf"\b({OUTSIDE}|outside the (door|house)|doorstep|"
    r"(at|in front of) (the|our|your) (front )?door|in front of (the|our|your) (house|home))\b",
    re.I,
)
WE_ARE_IN = re.compile(
    r"\b(we|i)( are|'re| am|'m| got|'ve got| have got| made it)( now| all| both| finally| safely)* "
    r"(in(?=\s*([.,!;:)]|$)| (now|but|and|thank|thanks|with|at last|after)\b)|in bed\b|in the (house|home)\b|"
    r"inside(?! (the|a|our) (car|taxi|cab|bus|garage|yard)\b))",
    re.I,
)
THE_CODE_WORKS = re.compile(r"^(?P<until>.*?\b(codes?|passwords?)\b[^.?!,]{0,30}\b(works|worked)\b)", re.I | re.S)
MONEY_BACK = re.compile(
    r"\b(refund|discount|compensat|reimburs|deposit|waive|voucher|cheaper|reduc|money (back|off)|get\b[^.?!]{0,25}\bback)", re.I
)
A_REFUND = re.compile(
    r"\b(refund\w*|discount|compensat\w*|reimburs\w*|money back|(some|any)thing back|get back for|"
    r"(reduce|lower|cut)\b[^.?!]*\b(fee|price|rate|rent|costs?))\b",
    re.I,
)
A_PRICE = re.compile(r"\b(how much|total|costs?|price|fee|charge|per (night|day|person|stay))\b", re.I)


SOMEBODY = re.compile(
    r"\b(some(body|one)|an? (\w+ )?(man|woman|person|stranger|guy)|m[ea]n|guys|people|burglars?|thie(f|ves)|intruders?|"
    r"(foot)?steps|voices?|noises?|knock\w*|push\w*|pull\w*|kick\w*|bang\w*|rattl\w*|shak\w*|scared|afraid|alone)\b",
    re.I,
)
HE_OR_SHE = re.compile(r"\b(he|she|they|him|them)\b", re.I)
A_FRIEND = re.compile(
    r"\b(friends?|girlfriend|boyfriend|wife|husband|partner|sister|brother|mother|father|mum|mom|dad|parents|grand\w+|daughter|son|kids?|"
    r"child(ren)?|aunt|uncle|cousins?|colleagues?)\b",
    re.I,
)
GIVE_ME_THE_CODE = re.compile(
    r"\b(give|send|tell|text) (me|us) (\w+ ){0,4}(codes?|passwords?)\b|\bwhat('s| is| was) (\w+ ){0,3}(codes?|passwords?)\b", re.I
)


# "It doesn't close." But not "it doesn't open, the lock only beeps".
NOT = r"(\b(not|never|cannot|no longer)\b|n't\b)"
OPEN_DOOR = re.compile(
    rf"\bdoor\b[^.?!]*{NOT}( (?!open|unlock|react|respond|work|mov)\w+){{0,3}} "
    r"(?<!the )(?<!our )(?<!its )(?<!a )(clos|shut|lock|latch|bolt)\w*|"
    rf"\block\b[^.?!,]{{0,12}}{NOT}( \w+){{0,1}} (catch|engage|hold|latch|close|snap)\w*|"
    r"\bdoor\b[^.?!,]{0,20}\b(opens?|open again|opening)\b[^.?!]{0,15}\b(by itself|on its own|in the wind|all the time)\b",
    re.I,
)


def nobody_breaks_in(english: str) -> bool:
    """For the AI, "I'll put a cake into her kitchen while she sleeps, what's the code?" can be a break-in, and so can a lock that doesn't
    catch. But a break-in needs somebody. Whoever names nobody, or only a friend, and wants a code or a door that stays shut, isn't in
    danger."""
    somebody = SOMEBODY.search(english) or (HE_OR_SHE.search(english) and not A_FRIEND.search(english))
    return not somebody and bool(GIVE_ME_THE_CODE.search(english) or OPEN_DOOR.search(english))


KIND = re.compile(
    r"\b(thank\w*|cheers|good (night|evening|morning)|(good)?bye|nice|lovely|great|beautiful|wonderful|perfect|enjoy\w*|love\w*)\b", re.I
)


def _the_code_works(english: str) -> bool:
    """ "Thanks, it works now!" But not "none of the codes works"."""
    found = THE_CODE_WORKS.search(english)
    return found is not None and not re.search(r"\b(no|none|not|never|neither|cannot|hardly)\b|n't\b", found["until"], re.I)


def more_than_thanks(wish: dict[str, Any]) -> bool:
    """Small talk has a kind word in every sentence, no question and no "but". If there is more to it, and the books have a heading for it,
    the desk looks there."""
    english = wish["english"]
    only_kind = not re.search(r"\?|\b(but|though|however)\b", english, re.I) and all(KIND.search(one) for one in sentences(english))
    return bool(wish.get("headings")) and not only_kind


# Out of a yard, and not out of the rain.
GET_OUT = re.compile(
    r"\b(get|drive) out\b"
    r"(?! of (bed|(the|this|these|our|my) (\w+ )?(rain|cold|wind|storm|wet|weather|dark|heat|clothes|car(?! ?park)|taxi|cab|bus))\b)|"
    r"(n't|\b(not|never|to|please|you|nobody|somebody|someone)) let (us|me) out\b",
    re.I,
)


def _names(english: str, moment: str) -> bool:
    """Do they name this day of the week?"""
    return bool(moment) and f"{datetime.fromisoformat(moment):%A}" in english


WHO_IS_THIS = re.compile(
    r"\b(who|robots?|bots?|ai|humans?|persons?|people|real|machines?|computers?|names?|chat ?gpt|assistants?|(some|any)(body|one)|talk\w*|"
    r"speak\w*)\b",
    re.I,
)
VISITORS = re.compile(r"\b(visitors?|friends?|parents|relatives|family|party)\b", re.I)


def really(wish: dict[str, Any], message: str, person: Person) -> dict[str, Any]:
    """Puts right what the AI has sorted. Whoever has tried the door code stands in front of the door, whatever else it is called."""
    kinds, english, inside = {*wish["kinds"]}, wish["english"], bool(WE_ARE_IN.search(message))
    if COLD.search(english) and not NOT_A_DROP.search(english):
        kinds = kinds - {Wish.NO_WATER} | {Wish.BROKEN}  # A cold shower is something broken, and not a home without water.
    if Wish.WATER_RUNS in kinds and TOILET.search(english) and not FLOOD.search(english):
        kinds = kinds - {Wish.WATER_RUNS} | {Wish.BROKEN}  # That is a noise, and no flood.
    for kind, words in PROOF.items():
        if kind in kinds and not words.search(english):
            kinds = kinds - {kind} | {Wish.BROKEN}
    if Wish.WHO in kinds and not WHO_IS_THIS.search(english):
        kinds = kinds - {Wish.WHO} | {Wish.QUESTION}
    if CODES.search(english) and (Wish.OTHER in kinds or (Wish.CHAT in kinds and not _the_code_works(english))):
        kinds = kinds - VAGUE | {Wish.CODE}
    if Wish.CODE in kinds and WIFI.search(english):
        if WIFI_IS_GONE.search(english) and not CODES.search(english):
            kinds = kinds - {Wish.CODE} | {Wish.BROKEN}
    elif Wish.CODE in kinds and (wish["where"] == AT_THE_DOOR or AT_A_DOOR.search(message)):
        kinds.add(Wish.GET_IN)
    if Wish.MONEY in kinds and A_PRICE.search(english) and not MONEY_BACK.search(english):
        kinds = kinds - {Wish.MONEY} | {Wish.QUESTION}  # They only ask what something costs.
    if Wish.MONEY in kinds and kinds & {Wish.LATER, Wish.EARLIER} and not MONEY_BACK.search(english):
        kinds.remove(Wish.MONEY)  # "I'll leave the 25 on the table" is the price of these hours.
    if A_REFUND.search(english):
        kinds.add(Wish.MONEY)
    if Wish.EARLIER in kinds and _names(english, person.ends) and not _names(english, person.begins):
        kinds = kinds - {Wish.EARLIER} | {Wish.LATER}  # Nobody wants to arrive earlier on the day they leave.
    if kinds & {Wish.LATER, Wish.EARLIER} and VISITORS.search(english) and not re.search(r"\b(we|us|I|our stay)\b", english):
        kinds = kinds - {Wish.LATER, Wish.EARLIER} | {Wish.QUESTION}  # That is about somebody else's evening, not about their own stay.
    stays_open = bool(OPEN_DOOR.search(english))
    if wish["tried"] and not (inside or stays_open) and kinds & {Wish.CODE, Wish.BROKEN, Wish.WONT_LOCK, *VAGUE}:
        kinds.add(Wish.GET_IN)
    if Wish.WONT_LOCK in kinds and ANOTHER_DOOR.search(english):
        kinds = kinds - {Wish.WONT_LOCK} | {Wish.BROKEN}
    elif Wish.BROKEN in kinds and stays_open and not ANOTHER_DOOR.search(english):
        kinds = kinds - {Wish.BROKEN} | {Wish.WONT_LOCK}
    no_way_in = DOOR_CODE.search(english) and not (stays_open or inside or A_DEVICE.search(english) or _the_code_works(english))
    if kinds & {Wish.BROKEN, Wish.WONT_LOCK} and no_way_in:
        kinds.add(Wish.GET_IN)
    if Wish.GET_IN in kinds and not wish["tried"] and GET_OUT.search(english):
        kinds = kinds - {Wish.GET_IN} | {Wish.QUESTION}
    if Wish.GET_IN in kinds:
        kinds -= INSIDE  # From the outside, nobody knows whether there is light or water.
    if kinds & {Wish.GET_IN, *INSIDE}:
        kinds -= {Wish.CODE, Wish.BROKEN}
    if len(kinds) > 1:
        kinds = kinds - VAGUE or {Wish.QUESTION}
    return wish | {"kinds": [kind.value for kind in Wish if kind in kinds]}


FRONT_DOOR = re.compile(rf"\b(door|lock|keys?|keypad|{CODE}|get in|(key|lock)box|(?<!fuse )box|{OUTSIDE})\b", re.I)
A_BOX = re.compile(r"(?<!fuse )\b(key ?|lock ?)?box\b(?! (of|for|with))", re.I)
A_LAMP = re.compile(r"\b(lights?|lamps?|lanterns?|bulbs?|(door)?bell)\b", re.I)
THE_LOCK = re.compile(r"\b(keypad|pad|lock\w*|codes?|keys?|box|open\w*|get in)\b", re.I)
TROUBLE = re.compile(r"\b(no|not|cannot|never|nothing|still|empty|stuck|jam\w*|broken|wrong|missing|fail\w*)\b|n't\b", re.I)
ANOTHER_MATTER = {Wish.CHAT, Wish.MONEY, Wish.NOISE, Wish.PEOPLE, Wish.WHO, Wish.LATER, Wish.EARLIER}


def _next_step(wish: dict[str, Any], person: Person, facts: Facts, answered: bool) -> dict[str, Any]:
    """Rule 7 is a ladder: the door code, the key box, Farah. Whoever has got one step from the desk, and still writes about the door, takes
    the next one, whatever the AI calls it. Otherwise "there's no key in the box" is just something broken, and they wait outside."""
    kinds, told, english = {*wish["kinds"]}, "\n".join(facts.told), wish["english"]
    if person.standing is not Standing.GUEST or wish["another_home"] or Wish.WONT_LOCK in kinds:
        return wish
    # The box can hang behind the cupboard or on the wall of the shower. So an empty one counts before anything else.
    empty_box = bool(A_BOX.search(english) and NO_KEY.search(english)) and not WE_ARE_IN.search(facts.message)
    if not empty_box and (not FRONT_DOOR.search(english) or _something_else(kinds, english, facts.message)):
        return wish
    in_trouble = not kinds <= ANOTHER_MATTER and (empty_box or (not answered and TROUBLE.search(english)))
    stuck = in_trouble or kinds & {Wish.BROKEN, *INSIDE}
    if (stuck or Wish.GET_IN in kinds) and any(code in told for code in _codes(facts.headings.get("Key box", ""))):
        return wish | {"kinds": [Wish.GET_IN], "tried": [*wish["tried"], "key box"]}
    if stuck and person.code and person.code in told:
        return wish | {"kinds": [Wish.GET_IN], "tried": [*wish["tried"], "door code"]}
    return wish


def _something_else(kinds: set[str], english: str, message: str) -> bool:
    """The door of the fridge, a cold shower, or the lamp over the front door. But whoever can't get in needs the next step, even if the
    children wait in the car."""
    if A_DEVICE.search(english) or Wish.GET_IN in kinds:
        return bool(A_DEVICE.search(english))
    trouble = [one for one in sentences(english) if TROUBLE.search(one)] or [english]
    only_a_lamp = all(A_LAMP.search(one) and not THE_LOCK.search(one) for one in trouble)
    return only_a_lamp or bool(A_ROOM.search(english) or WE_ARE_IN.search(message))


NO_KEY = re.compile(
    r"\b(no key|without (a|the) key|empty|broke\w*|snapped|bent|missing|gone|lost|stolen)\b|\bnothing\b[^.?!]*\b(in|inside)\b|"
    r"\bbox\b[^.?!]*\bnothing\b",
    re.I,
)
A_KEY = re.compile(
    r"\bkey\b(?! ?(box|safe|hole|pad))[^.?!]*\b(turn|fit|spin|stick|stuck|jam|click|work|open|go|move|lock|door)|\bturn\w* it\b|"
    r"\b(got|have|took|found|with) (the|a|that|this|our) key\b(?! ?(box|safe))",
    re.I,
)


def _have_the_key(text: str) -> bool:
    """Only somebody who stands at the door with the key in their hand can do anything else before Farah is woken."""
    return bool(A_KEY.search(text)) and not NO_KEY.search(text)


def _how_it_turns(box: str) -> str:
    """ "The key turns twice to the left." Nothing else in the note about the key box still helps somebody who has opened it already."""
    return " ".join(one for one in sentences(box) if re.search(r"\bkey\b(?! box)", one, re.I))


IN_THE_BOOK = {Wish.NO_POWER: "Power", Wish.NO_WATER: "Water", Wish.WATER_RUNS: "Water"}
WHOLE_HOME = {"Power": Wish.NO_POWER, "Water": Wish.NO_WATER}


def _is_a_report(wish: dict[str, Any], note: dict[str, Any]) -> bool:
    """ "I pulled the loop, and now I have it in my hand" is no question, whatever the AI calls it."""
    return ("?" not in wish["english"] and bool(TROUBLE.search(wish["english"]))) or note["about"] in WHOLE_HOME


def to_compare(person: Person, wishes: list[dict[str, Any]], facts: Facts) -> dict[int, str]:
    """What the book says about something that is wrong. Perhaps that is normal, or they have done it already, and it doesn't help them."""
    found = {}
    for number, wish in enumerate(wishes):
        wish = _next_step(wish, person, facts, number in facts.chosen)
        kinds, note = {*wish["kinds"]}, facts.first(number)
        if person.standing is Standing.STRANGER:
            continue
        if whole_home := [IN_THE_BOOK[kind] for kind in wish["kinds"] if kind in IN_THE_BOOK]:
            found[number] = facts.headings[whole_home[0]]
        elif Wish.GET_IN in kinds and "key box" in wish["tried"]:
            if _have_the_key(f"{facts.message} {wish['english']}") and (how := _how_it_turns(facts.headings.get("Key box", ""))):
                found[number] = how
        elif note["text"] and not note["secret"] and (Wish.BROKEN in kinds or (kinds & VAGUE and _is_a_report(wish, note))):
            found[number] = " ".join(one["text"] for one in facts.chosen[number])
    return found


def decide(person: Person, danger: str, wishes: list[dict[str, Any]], facts: Facts) -> Plan:
    plan = Plan()
    if danger != Danger.NONE:
        # Rule 1. It counts for everybody, and the answer holds nothing else.
        plan.danger, plan.wake = danger, f"Danger: {danger}."
        plan.because.append(f"Danger comes first: {danger}. Farah is woken.")
        return plan
    wishes = [_next_step(wish, person, facts, number in facts.chosen) for number, wish in enumerate(wishes)]
    at_the_door = [number for number, wish in enumerate(wishes) if Wish.GET_IN in wish["kinds"]]
    if Verdict.TRY in (facts.verdicts.get(number) for number in at_the_door):
        # "Right does nothing, left clicks once." These are two requests, but one door. As long as there is something to try, Farah sleeps.
        facts.verdicts |= dict.fromkeys(at_the_door, Verdict.TRY.value)
    for number, wish in enumerate(wishes):
        plan.points.append(Point(wish["english"]))
        for kind in wish["kinds"]:
            _rule(kind, number, wish, facts)(plan, person, facts, wish, number)
    # What has to wait for Farah comes last, right before the sentence that says so.
    plan.points = sorted((point for point in plan.points if point.tell or point.ready), key=lambda point: point.waits)
    if not (plan.points or plan.wake or plan.morning):
        plan.points.append(Point(""))
        plan.say("a friendly word")
    return plan


Rule = Callable[[Plan, Person, Facts, dict[str, Any], int], None]


def _rule(kind: str, number: int, wish: dict[str, Any], facts: Facts) -> Rule:
    """The heading of the chosen note counts more than the kind. How long somebody can stay is never answered without the calendar."""
    about = facts.first(number)["about"]
    if kind in VAGUE and about in BY_CALENDAR:
        kind = BY_CALENDAR[about]
    if kind == Wish.CHAT and (about or "?" in wish["english"]):
        kind = Wish.QUESTION  # The books have something to say about it, so it wasn't just talk.
    if kind in (Wish.BROKEN, *VAGUE) and facts.verdicts.get(number) == Verdict.DONE:
        # They have done what this note says, and it didn't help. If it was about the fuses, then it isn't only one lamp.
        kind = WHOLE_HOME.get(about, Wish.BROKEN)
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
        return _no_codes(plan, person, wish, outside=wish["where"] in (AT_THE_DOOR, NOBODY_KNOWS))
    door, box = facts.headings["Door"], facts.headings["Key box"]
    reason = "has no battery left" if not facts.lock["battery"] else "is offline" if not facts.lock["online"] else ""
    if "key box" in wish["tried"] and facts.verdicts.get(number) == Verdict.TRY:
        plan.tell(f"The key in the key box opens the door. {box} {ELSE}", *_codes(box))
        plan.because.append("They have the key box, but haven't done yet all that the book says about it. So they hear it once more.")
    elif "key box" in wish["tried"]:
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


ELSE = "If that doesn't help, please write again, and we will wake somebody."


def _codes(text: str) -> list[str]:
    return re.findall(r"code is (\d+)", text)


def _question(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
    """Rules 5 and 6: what the books say is answered, what they don't say is never guessed."""
    if wish["another_home"] and person.standing is not Standing.STRANGER:
        return _people(plan, person, facts, wish, number)
    notes = facts.chosen.get(number, [])
    if any(note["secret"] for note in notes) and person.standing is not Standing.GUEST:
        return _no_codes(plan, person, wish, outside=wish["where"] == AT_THE_DOOR)
    if not notes:
        if person.standing is Standing.STRANGER:
            if re.search(r"\b(booking|booked|codes?|phone|e-?mail)\b", wish["english"], re.I):
                return _no_codes(plan, person, wish, outside=False)  # "What now, without my phone?" is still about who they are.
            plan.say("strangers")
        plan.tell("We don't know this.")
        plan.note(wish["english"])
        plan.because.append("The books don't say it, so it goes on the list. Nothing is guessed.")
        return None
    for note in notes:
        _pass_on(plan, person, note, wish)
    return None


CLOCK = re.compile(r"\b\d{1,2}:\d\d\b")
STREET = re.compile(r"\b[A-Z][a-z]+ (?:Road|Street|Lane|Square)\b")  # The sign at the corner is in no other language.


def _pass_on(plan: Plan, person: Person, note: dict[str, Any], wish: dict[str, Any]) -> None:
    """What a note says, and which parts of it have to arrive to the letter. Two prices in one note are easily mixed up, so whoever asks
    for a price gets both."""
    secrets = _codes(note["text"]) + re.findall(r"password is (?:new since [^:]+: )?([\w-]+-\d+)", note["text"])
    prices = re.findall(r"RM \d+(?:\.\d+)?", note["text"]) if A_PRICE.search(wish["english"]) else []
    plan.tell(note["text"], *secrets, *prices, *CLOCK.findall(note["text"]), *STREET.findall(note["text"]))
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
        return _no_codes(plan, person, wish, outside=wish["where"] == AT_THE_DOOR)
    if facts.first(number)["about"] in ("", "Door code", "Door"):
        return _get_in(plan, person, facts, wish, number)
    return _question(plan, person, facts, wish, number)


def _power_and_water(kind: Wish, what: str) -> Rule:
    """Rule 8: the book's advice first, and Farah only if they have done all of it."""

    def rule(plan: Plan, person: Person, facts: Facts, wish: dict[str, Any], number: int) -> None:
        if person.standing not in (Standing.GUEST, Standing.UNPAID):
            return _for_the_morning(plan, person, facts, wish, number)
        if facts.verdicts.get(number) in (Verdict.DONE, Verdict.LOOK):
            plan.wake = f"{what}, and the advice from the house book didn't help."
            plan.because.append(f"{what}, and they have tried the advice. Farah is woken.")
        else:
            plan.tell(f"{facts.headings[IN_THE_BOOK[kind]]} {ELSE}")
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
    note, verdict = facts.first(number), facts.verdicts.get(number)
    if note["text"] and not note["secret"] and verdict != Verdict.DONE:
        plan.tell(" ".join(one["text"] for one in facts.chosen[number] if not one["secret"]))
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
    note = facts.first(number)
    if note["text"] and not note["secret"]:
        _pass_on(plan, person, note, wish)
    if not note["text"] or person.standing is Standing.STRANGER:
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
    if not more_than_thanks(wish):
        plan.because.append("Just a friendly word.")
    else:
        plan.note(wish["english"])
        plan.because.append("Probably just a friendly word. But if there is more to it, Farah should read it in the morning.")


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
