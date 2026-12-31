"""The night desk. A guest's message goes in, an answer comes out, and this is the whole way in between:

    who > danger, translate, read > look twice, sort > look up > choose > (compare), (calendar) > decide > write > check > send, errands
    and if Farah was woken: > wait for Farah > pass on

The AI only fills in small forms: is it danger, what does it say in English, what do they want, what kind of request is it, which note
answers it, have they tried its advice, and the answer in their language. It answers most of them quickly. Only where it finds nothing, or
where two quick looks don't agree, does it get more time to think. Everything else is code, and code decides. The state is saved after every
step, so when a computer dies, another one goes on with the next step.
"""

import asyncio
import operator
import re
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from nightdesk import check
from nightdesk.book import TOWN, Book, Note, british, is_elsewhere, number_of
from nightdesk.decide import (
    ANOTHER_DOOR,
    BOOKED,
    BY_CALENDAR,
    CODES,
    Facts,
    Plan,
    decide,
    more_than_thanks,
    nobody_breaks_in,
    really,
    to_compare,
)
from nightdesk.errands import Doors, Errands
from nightdesk.forms import (
    AHEAD,
    ANSWER,
    AT_THE_DOOR,
    COMPARING,
    DANGER,
    HOME,
    LANGUAGES,
    LOOK_TWICE,
    NOBODY_KNOWS,
    NONE,
    READING,
    WHERE,
    Danger,
    Verdict,
    Wish,
    answers,
    choice,
    one_by_one,
    places,
    prompt,
    sorting,
)
from nightdesk.hostaway import Hostaway
from nightdesk.model import Down, Model
from nightdesk.people import Person, Standing, day, in_malaysia, who
from nightdesk.ready import in_plain_words, join, whole
from nightdesk.vectors import Vectors

SILENT = "the AI is silent"
DOOR_CODE = Note("code", 1, "Door code", "The code that opens the door of this home during their stay.")
HIDDEN = {"Wi-Fi": "only the name of the network and its password", "Key box": "only where it is and its code"}
HEADINGS: dict[str, tuple[str, ...]] = {
    Wish.GET_IN: ("Door", "Key box"),
    Wish.CODE: ("Door", "Key box"),
    Wish.NO_POWER: ("Power",),
    Wish.NO_WATER: ("Water",),
    Wish.WATER_RUNS: ("Water",),
    Wish.LATER: ("Leaving later",),
    Wish.EARLIER: ("Arriving earlier",),
    Wish.NOISE: ("Night guard",),
}
NOTHING = {"heading": NONE, "answers": False}
# An alarm too many costs Farah an hour of sleep. One too few can cost a life.
BEYOND_DOUBT = {Danger.GAS, Danger.FIRE, Danger.HURT}
NO_ONE = {"nobody", "no one", "none", ""}
SEARCHED = {Wish.QUESTION, Wish.CODE, Wish.BROKEN, Wish.FAVOUR}
TRIES = 3  # two in the AI's own words, and one that only translates ours


def _merge(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    return a | b


class State(TypedDict, total=False):
    conversation: int
    message: int  # the guest's message that woke the desk
    covered: list[int]  # the ones that the desk has answered before
    covers: list[int]  # the ones that this answer is for
    listing: int
    home: str
    by: str  # sms or email
    now: str  # when they wrote. Not when the desk got around to it.
    earlier: list[str]
    asked: str
    person: dict[str, Any]
    danger: str
    happens: str  # what the first look at the message has seen,
    in_danger: str  # and who is in danger because of that
    english: str  # what they ask, translated
    reading: dict[str, Any]
    wishes: list[dict[str, Any]]
    found: Annotated[dict[str, Any], _merge]
    plan: dict[str, Any]
    answer: str
    writer: str  # ai or code
    wrong: list[str]
    tries: int
    farah: str
    log: Annotated[list[dict[str, Any]], operator.add]


class Run(TypedDict, total=False):
    """What belongs to this run only, and is never saved."""

    still_mine: Callable[[], Awaitable[bool]]


def _log(step: str, title: str, by: str, *lines: str) -> list[dict[str, Any]]:
    return [{"step": step, "title": title, "by": by, "lines": [*lines]}]


class Desk:
    def __init__(self, hostaway: Hostaway, doors: Doors, errands: Errands, book: Book, vectors: Vectors, model: Model) -> None:
        self.hostaway, self.doors, self.errands = hostaway, doors, errands
        self.book, self.vectors, self.model = book, vectors, model

    def graph(self, memory: BaseCheckpointSaver[Any] | None = None) -> CompiledStateGraph[State, Run, State, State]:
        graph = StateGraph(State, context_schema=Run)
        graph.add_node("who", self.who)
        graph.add_node("danger", self.is_it_danger)
        graph.add_node("translate", self.translate)
        graph.add_node("read", self.read)
        graph.add_node("look twice", self.look_twice)
        graph.add_node("sort", self.sort)
        graph.add_node("look up", self.look_up)
        graph.add_node("choose", self.choose)
        graph.add_node("compare", self.compare)
        graph.add_node("calendar", self.calendar)
        graph.add_node("decide", self.decide)
        graph.add_node("write", self.write)
        graph.add_node("check", self.check)
        graph.add_node("send", self.send)
        graph.add_node("errands", self.run_errands)
        graph.add_node("wait for Farah", self.wait_for_farah)
        graph.add_node("pass on", self.pass_on)
        graph.add_edge(START, "who")
        for first in ("danger", "translate", "read"):
            graph.add_edge("who", first)
        for second in ("look twice", "sort"):
            graph.add_edge(["danger", "translate", "read"], second)
        graph.add_edge(["look twice", "sort"], "look up")
        graph.add_edge("look up", "choose")
        graph.add_conditional_edges("choose", self.what_next, ["compare", "calendar", "decide"])
        graph.add_edge("compare", "decide")
        graph.add_edge("calendar", "decide")
        graph.add_edge("decide", "write")
        graph.add_edge("write", "check")
        graph.add_conditional_edges("check", self.is_it_right, ["write", "send", "errands"])
        graph.add_conditional_edges("send", self.is_farah_awake, ["wait for Farah", END])
        graph.add_edge("wait for Farah", "pass on")
        return graph.compile(checkpointer=memory)

    async def who(self, state: State) -> State:
        thread = await self.hostaway.conversation(state["conversation"])
        listing, messages, booking = await asyncio.gather(
            self.hostaway.listing(thread["listingMapId"]), self.hostaway.messages(thread["id"]), self._booking(thread["reservationId"])
        )
        # Everything that the guest has written since the last answer belongs to this one.
        since = max((m["id"] for m in messages if not m["isIncoming"] and m["id"] < state["message"]), default=0)
        new = [m for m in messages if m["isIncoming"] and m["id"] > since and m["id"] not in state.get("covered", [])]
        now = in_malaysia(new[-1]["date"])
        person = who(booking, listing["id"], now)
        lock = {"lock": await self.doors.lock(listing["id"])} if person.standing is Standing.GUEST else {}
        return {
            "found": lock,
            "covers": [m["id"] for m in new],
            "listing": listing["id"],
            "home": listing["name"],
            "by": new[-1]["communicationType"],
            "now": now.isoformat(),
            "earlier": [f"{'Guest' if m['isIncoming'] else 'Desk'}: {m['body']}" for m in messages if m["id"] < new[0]["id"]][-10:],
            "asked": "\n".join(m["body"] for m in new),
            "person": person.as_dict(),
            "log": _log("who", "Who is writing?", "code", _about(person, listing["name"])),
        }

    async def _booking(self, number: int | None) -> dict[str, Any] | None:
        return await self.hostaway.reservation(number) if number else None

    @staticmethod
    def _said(state: State) -> str:
        """The conversation. As soon as their last message is translated, the English one stands there."""
        before = ["What was written before:", *state["earlier"], ""] if state["earlier"] else []
        return "\n".join([*before, "Their last message:", state.get("english", state["asked"])])

    def _conversation(self, state: State) -> str:
        """The same, but with what the desk knows about them. "The pad is dead" is easy to understand for somebody who also knows that the
        battery of the lock is empty."""
        about, lock = [f"Who writes: {_about(Person.from_dict(state['person']), state['home'])}"], state["found"].get("lock")
        if lock and not (lock["battery"] and lock["online"]):
            about.append(f"The lock of the front door: {_works(lock)}.")
        return "\n".join([*about, "", self._said(state)])

    async def is_it_danger(self, state: State) -> State:
        """Rule 1 has a step of its own. When one question asks for everything, danger is what gets lost."""
        try:
            seen = await self.model.fill("danger", prompt("danger"), self._conversation(state), DANGER)
        except Down:
            # Nobody has understood this message, so a person has to read it. It could be anything.
            return {"danger": SILENT, "log": _log("danger", "Is anybody in danger?", "ai", "The AI doesn't answer.")}
        lines = [seen["happens"], "No danger." if seen["danger"] == Danger.NONE else f"Yes: {seen['danger']}."]
        log = _log("danger", "Is anybody in danger?", "ai", *lines)
        return {"danger": seen["danger"], "happens": seen["happens"], "in_danger": seen["who"].strip(), "log": log}

    async def look_twice(self, state: State) -> State:
        """Nobody should sleep through a danger, and nobody should be chased out into the rain because of a red light on a lock. So a second
        question looks for danger in another way. If the two don't agree, a third one decides, with more time to think. But whoever has seen
        gas, fire or somebody hurt is never overruled: the AI knew that this home has no gas, and wanted to let them sleep in the smell."""
        first = state["danger"]
        if first == SILENT or first in BEYOND_DOUBT:
            return {}
        listing = None if state["person"]["standing"] == Standing.STRANGER else state["listing"]
        fuses = (
            await self.book.heading(listing, "Power", secrets=False) if listing else None
        )  # Water behind the clock is only water. Or is it?
        question = "\n".join([self._conversation(state), *(["", "The house book says:", fuses.line] if fuses else [])])
        try:
            ahead = await self.model.fill("ahead", prompt("ahead"), question, AHEAD)
            both = {first, ahead["danger"]}
            if Danger.BREAK_IN in both and both <= {Danger.NONE, Danger.BREAK_IN} and nobody_breaks_in(state["english"]):
                twice = _log("danger", "Look twice", "code", "Nobody is breaking in. The message is only about a code or a lock.")
                return {"danger": Danger.NONE.value, "log": twice}
            # "The child is in danger. Danger: none." Whoever contradicts themselves like that was too quick.
            contradicts = first == Danger.NONE and state["in_danger"].lower() not in NO_ONE
            if ahead["danger"] == first and not contradicts:
                return {}
            seen = [
                f"One of them says: {state['happens']} Who is in danger: {state['in_danger'] or 'nobody'}. Danger: {first}.",
                f"The other one says: {ahead['worst']} Danger: {ahead['danger']}.",
            ]
            third = await self.model.fill("look twice", prompt("look-twice"), "\n".join([question, "", *seen]), LOOK_TWICE)
        except Down:
            return {}
        says = "No danger." if third["danger"] == Danger.NONE else f"Yes: {third['danger']}."
        return {"danger": third["danger"], "log": _log("danger", "Look twice, and take more time", "ai", third["why"], says)}

    async def translate(self, state: State) -> State:
        """The steps after this one work with English only. That is the language of the house books."""
        if check.is_english(state["asked"]):
            return {"english": state["asked"]}
        parts = check.sentences(state["asked"])
        numbered = [f"{number}. {part}" for number, part in enumerate(parts, 1)]
        question = "\n".join([self._conversation(state), "", "The sentences to translate:", *numbered])
        try:
            translated = (await self.model.fill("english", prompt("english"), question, one_by_one(len(parts))))["sentences"]
        except Down:
            translated = []
        english = _in_british(" ".join(translated))
        if not english or english == state["asked"]:
            return {"english": state["asked"]}
        return {"english": english, "log": _log("translate", "What does it say in English?", "ai", english)}

    async def read(self, state: State) -> State:
        """Takes the message apart into requests that make sense on their own."""
        title = "What do they want?"
        try:
            filled = await self.model.fill("read", prompt("read"), self._conversation(state), READING)
        except Down:
            reading = {"language": check.spoken(state["asked"]) or "en", "requests": [], "silent": True}
            return {"reading": reading, "log": _log("read", title, "ai", "The AI doesn't answer.")}
        requests = [{name: _in_british(text) for name, text in one.items()} for one in filled["requests"] if one["english"].strip()]
        # Code knows a language by its most common words. Only where that isn't clear does the AI's opinion count.
        reading = {"language": check.spoken(state["asked"]) or filled["language"], "requests": requests}
        return {
            "reading": reading,
            "log": _log("read", title, "ai", *([one["english"] for one in requests] or ["Nothing. It's just a friendly word."])),
        }

    async def sort(self, state: State) -> State:
        """Two quick looks at the same time: one reads only what they have written, the other one also knows who they are. If the two don't
        agree, a third one decides, with more time to think."""
        requests = state["reading"]["requests"]
        if not requests or state["danger"] in BEYOND_DOUBT:
            return {"wishes": []}
        person, english, both = Person.from_dict(state["person"]), state["english"], f"{state['asked']}\n{state['english']}"
        booked = person.standing is not Standing.STRANGER
        own = f"The home that they have booked: {state['home']}" if booked else "They have no booking."
        alone, whole = ("\n".join([own, text, "", *_requests(requests)]) for text in (self._said(state), self._conversation(state)))
        first, second, headings, where = await asyncio.gather(
            self._kinds_of("sort", alone, len(requests)),
            self._kinds_of("sort", whole, len(requests)),
            self._where_to_look(state, booked),
            self._where_they_are(state),
        )
        # "They are locked out" is only words as long as nobody has sorted it. So a person has to read it.
        silent: State = {
            "wishes": [],
            "reading": state["reading"] | {"silent": True},
            "log": _log("sort", "What kind of request is it?", "ai", "The AI doesn't answer."),
        }
        if not first or not second:
            return silent

        def sorted_as(kinds: list[dict[str, Any]]) -> list[dict[str, Any]]:
            """What the AI says, put right by code."""
            wishes = [
                really(one | kind | place | where, english, person) for one, kind, place in zip(requests, kinds, headings, strict=True)
            ]
            for wish in wishes:
                says = wish["another_home"]
                wish["another_home"] = is_elsewhere(both, wish["english"], state["home"], _is_about_codes(wish), says)
            return wishes

        one, other = sorted_as(first), sorted_as(second)
        log = _log("sort", "What kind of request is it?", "ai", *_kinds_in_words(one))
        if _what_counts(one) == _what_counts(other):
            return {"wishes": one, "log": log}
        opinions = ["One of them says:", *_kinds_in_words(one), "", "The other one says:", *_kinds_in_words(other)]
        if not (more_time := await self._kinds_of("sort again", "\n".join([whole, "", *opinions]), len(requests))):
            return silent
        third = sorted_as(more_time)
        return {"wishes": third, "log": log + _log("sort", "Sort it again, and take more time", "ai", *_kinds_in_words(third))}

    async def _kinds_of(self, form: str, question: str, requests: int) -> list[dict[str, Any]]:
        try:
            filled: list[dict[str, Any]] = (await self.model.fill(form, prompt(form.replace(" ", "-")), question, sorting(requests)))[
                "requests"
            ]
            return filled
        except Down:
            return []

    async def _where_they_are(self, state: State) -> dict[str, str]:
        """If somebody hasn't paid, this decides whether Farah is woken. Nobody else is asked about."""
        if state["person"]["standing"] != Standing.UNPAID:
            return {"where": NOBODY_KNOWS}
        try:
            return {"where": (await self.model.fill("where", prompt("where"), self._conversation(state), WHERE))["where"]}
        except Down:
            return {"where": AT_THE_DOOR}  # Better to wake Farah for nothing than to leave them in the rain.

    async def _where_to_look(self, state: State, booked: bool) -> list[dict[str, Any]]:
        """A question of its own, asked at the same time. Together with the kinds, it made the AI sort much worse."""
        requests, headings = state["reading"]["requests"], await self.book.headings(state["listing"] if booked else None)
        question = "\n".join([f"The headings: {', '.join(headings)}", "", self._conversation(state), "", *_requests(requests)])
        try:
            form = places(len(requests), headings)
            filled: list[dict[str, Any]] = (await self.model.fill("headings", prompt("headings"), question, form))["requests"]
            return filled
        except Down:
            return [{"headings": []} for _ in requests]

    async def look_up(self, state: State) -> State:
        """Only what this message needs. In danger, that is nothing."""
        kinds, lock = _kinds(state), state["found"].get("lock")
        if state["danger"] != Danger.NONE or not kinds:
            return {"wishes": []}
        book = await self._in_the_book(state)
        about_the_door = kinds & {Wish.GET_IN, Wish.CODE} or _got_a_code_before(state)
        lines = [*([f"The lock of the door: {_works(lock)}."] if lock and about_the_door else []), *book["log"]]
        return {"found": book["found"], "log": _log("look", "Look it up", "code", *lines) if lines else []}

    async def _in_the_book(self, state: State) -> Any:
        """Three ways into the books: the heading that code needs for its rules, the headings that the AI would look under, and the notes
        that are closest in meaning. The AI knows that a poodle is a pet. The vectors know that "starving" is close to "food"."""
        guest, stranger = state["person"]["standing"] == Standing.GUEST, state["person"]["standing"] == Standing.STRANGER
        wishes, listing = state["wishes"], None if stranger else state["listing"]
        # Any guest can turn out to stand in front of the door, whatever the AI calls it. So these two are always at hand.
        wanted = {heading for kind in _kinds(state) for heading in HEADINGS.get(kind, ())} | ({"Door", "Key box"} if guest else set())
        notes = [await self.book.heading(listing, about, secrets=guest) for about in sorted(wanted)]
        headings = {note.about: note.text for note in notes if note and note.text}
        # Somebody who has left and writes about "something else" misses a jacket. No note says where it is.
        staying = {Wish.OTHER} if guest or state["person"]["standing"] in (Standing.EARLY, Standing.UNPAID) else set()
        searched = [
            n
            for n, wish in enumerate(wishes)
            if ({*wish["kinds"]} & (SEARCHED | staying) or (Wish.CHAT in wish["kinds"] and more_than_thanks(wish)))
            and (stranger or not wish["another_home"])
        ]
        near: dict[str, list[dict[str, Any]]] = {}
        if searched:
            # Once with the request, and once with the whole message. What is missing in one of them is often said in the other.
            texts = [*(f"{wishes[n]['about']}: {wishes[n]['english']}" for n in searched), state["english"]]
            *each, whole = await self.book.search(listing, await self.vectors.of(texts), secrets=guest)
            for n, found in zip(searched, each, strict=True):
                code = [DOOR_CODE] if guest and Wish.CODE in wishes[n]["kinds"] else []
                named = [note for about in wishes[n]["headings"] if (note := await self.book.heading(listing, about, secrets=guest))]
                near[str(n)] = [note.as_dict() for note in dict.fromkeys([*code, *named, *found, *whole[:3]])]
        asked_for = [about for about in headings if any(about in HEADINGS.get(kind, ()) for kind in _kinds(state))]
        lines = [f"By heading: {', '.join(asked_for)}."] if asked_for else []
        lines += [f"Closest to “{wishes[int(n)]['english']}” {', '.join(note['about'] for note in found)}." for n, found in near.items()]
        return {"found": {"headings": headings, "near": near}, "log": lines}

    async def choose(self, state: State) -> State:
        """All requests in one question. "Where can we park? And what does it cost?" is one note for both, and that shows only together."""
        near: dict[str, list[dict[str, Any]]] = state["found"].get("near", {})
        if not near:
            return {"found": {"chosen": {}}}
        # All of them are in the question, also those that need no note. Otherwise the AI answers the second one in the first one's place.
        wishes, title = state["wishes"], "Which note answers it?"
        notes = {note["about"]: note for found in near.values() for note in found}
        question = "\n".join([_clock(state), self._conversation(state), "", *_requests(wishes), *_shown(notes)])
        try:
            filled = (await self.model.fill("choose", prompt("choose"), question, choice(len(wishes), [*notes])))["requests"]
        except Down:
            filled = [NOTHING] * len(wishes)
        chosen = {n: _answer_in(notes, filled[int(n)]) for n in near}
        log = _log("choose", title, "ai", *_answers(wishes, chosen))
        if state["person"]["standing"] == Standing.STRANGER:
            return {"found": {"chosen": {n: [note] for n, note in chosen.items() if note}}, "log": log}
        guest = state["person"]["standing"] == Standing.GUEST
        house = {note.about: note.as_dict() for note in await self.book.house(state["listing"], secrets=guest)}
        if left := [n for n in chosen if not chosen[n]]:
            again = await self._read_it_all(state, notes | house, left)
            chosen |= again
            log += _log("choose", "Read the whole house book", "ai", *_answers(wishes, again))
        return {"found": {"chosen": {n: [note, *_named_in(note, house)] for n, note in chosen.items() if note}}, "log": log}

    async def _read_it_all(self, state: State, notes: dict[str, dict[str, Any]], left: list[str]) -> dict[str, dict[str, Any] | None]:
        """Before the desk says that it doesn't know something, it reads the whole house book once more, and slowly."""
        requests, form = _requests([state["wishes"][int(n)] for n in left]), choice(len(left), [*notes], "thinks")
        question = "\n".join([_clock(state), self._conversation(state), "", *requests, *_shown(notes)])
        try:
            filled = (await self.model.fill("choose again", prompt("choose-again"), question, form))["requests"]
        except Down:
            filled = [NOTHING] * len(left)
        return {n: _answer_in(notes, one) for n, one in zip(left, filled, strict=True)}

    @staticmethod
    def what_next(state: State) -> list[str]:
        """If something is wrong, the book's advice is held against it. Whoever wants to stay longer needs a look into the calendar."""
        kinds, person = _kinds(state), Person.from_dict(state["person"])
        headings = {note["about"] for notes in state["found"]["chosen"].values() for note in notes}
        needs = ["compare"] if to_compare(person, state["wishes"], _facts(state)) else []
        if person.standing in BOOKED and (kinds & {*BY_CALENDAR.values()} or headings & {*BY_CALENDAR}):
            needs.append("calendar")
        return needs or ["decide"]

    async def compare(self, state: State) -> State:
        """Is it meant to be like this? Have they done that already? A small question, with the book's advice right beside it."""
        verdicts, lines = {}, []
        for number, text in to_compare(Person.from_dict(state["person"]), state["wishes"], _facts(state)).items():
            wrong = state["wishes"][number]["english"]
            question = f"{self._conversation(state)}\n\nWhat is wrong: {wrong}\n\nThe house book says:\n{text}"
            try:
                filled = await self.model.fill("compare", prompt("compare"), question, COMPARING)
                verdicts[str(number)] = filled["verdict"]
                if filled["steps"] and filled["verdict"] != Verdict.NORMAL:
                    # The steps count more than what the AI makes of them, and nobody gets to the last one without the others.
                    verdicts[str(number)] = (Verdict.DONE if filled["steps"][-1]["tried"] else Verdict.TRY).value
            except Down:
                verdicts[str(number)] = Verdict.DONE.value  # Better to wake Farah for nothing than to leave them in the dark.
            lines.append(f"“{text}” {verdicts[str(number)].capitalize()}.")
        return {"found": {"verdicts": verdicts}, "log": _log("compare", "Does the book help them?", "ai", *lines)}

    async def calendar(self, state: State) -> State:
        """Does anybody else arrive on the day they leave, or leave on the day they arrive?"""
        first, last = (datetime.fromisoformat(state["person"][end]).date() for end in ("begins", "ends"))
        days = await self.hostaway.calendar(state["listing"], first - timedelta(days=1), last)
        others = {other["id"]: other for one in days for other in one["reservations"]}.values()
        arrives = any(date.fromisoformat(other["arrivalDate"]) == last for other in others)
        leaves = any(date.fromisoformat(other["departureDate"]) == first for other in others)
        lines = [
            f"{day(state['person']['begins'])}: {'other guests leave' if leaves else 'nobody else leaves'}.",
            f"{day(state['person']['ends'])}: {'other guests arrive' if arrives else 'nobody else arrives'}.",
        ]
        found = {"somebody_arrives": arrives, "somebody_leaves": leaves}
        return {"found": found, "log": _log("look", "Look into the calendar", "code", *lines)}

    async def decide(self, state: State) -> State:
        if state["danger"] == SILENT or (state["danger"] == Danger.NONE and state["reading"].get("silent")):
            plan = Plan(wake=f"The AI is down, and somebody has to read this: {state['asked']}", danger=SILENT)
            plan.because.append("Nobody has understood the message, and it could be an emergency. So Farah is woken to read it.")
        else:
            plan = decide(Person.from_dict(state["person"]), state["danger"], state["wishes"], _facts(state))
        return {"plan": plan.as_dict(), "log": _log("decide", "Decide", "code", *plan.because)}

    async def write(self, state: State) -> State:
        """The AI may write it, and correct itself once. If that isn't good enough, it only translates our own plain sentences."""
        plan, code, before = state["plan"], state["reading"]["language"], state.get("wrong", [])
        language, title = LANGUAGES.get(code, "English"), "Write it again" if before else "Write the answer"
        if not (plain := in_plain_words(plan)):
            return {"answer": "", "writer": "code", "log": _log("write", title, "code", "All of it was ready long before tonight.")}
        last_try = state.get("tries", 0) == TRIES - 1
        if last_try and language == "English":
            return {"answer": plain, "writer": "code", "log": _log("write", title, "code", "This time in plain sentences, without AI.")}
        try:
            if last_try:
                filled = await self.model.fill("translate", prompt("translate").format(language=_politely(code)), plain, ANSWER)
                answer, how = filled["answer"], f"This time it only translates the plain sentences into {language}."
            else:
                form = answers(len(_facts_to_pass_on(state)))
                filled = await self.model.fill("write", prompt("write").format(language=language), _to_write(state, language), form)
                missing = not all(re.search(r"\w", line) for line in filled["lines"])
                answer, how = "" if missing else join(filled["lines"], code), f"In {language}."
        except Down:
            return {"answer": plain, "writer": "code", "log": _log("write", title, "code", "In plain sentences, without AI.")}
        return {"answer": check.tidy(answer), "writer": "ai", "log": _log("write", title, "ai", how)}

    async def check(self, state: State) -> State:
        """Code reads every answer of the AI before a guest does. What it adds to it was ready long before tonight."""
        title, plan, tries = "Check it before it goes out", state["plan"], state.get("tries", 0) + 1
        language = state["reading"]["language"]
        if state["writer"] == "code":
            return {"wrong": [], "answer": whole(state["answer"], plan, language)}
        wrong = check.problems(state["answer"], plan, language, f"{state['asked']} {_clock(state)}", last_try=tries == TRIES)
        if not wrong:
            good = "Every number in it comes from the books or the booking, and nothing is missing."
            return {
                "wrong": [],
                "tries": tries,
                "answer": whole(state["answer"], plan, language),
                "log": _log("check", title, "code", good),
            }
        if tries < TRIES:
            return {"wrong": wrong, "tries": tries, "log": _log("check", title, "code", "Stopped.", *wrong)}
        last = "Stopped again. They get the plain sentences in English."
        return {"wrong": [], "answer": whole(in_plain_words(plan), plan, language), "log": _log("check", title, "code", last, *wrong)}

    @staticmethod
    def is_it_right(state: State) -> list[str]:
        if state["wrong"]:
            return ["write"]
        return ["send", "errands"] if state["plan"]["wake"] or state["plan"]["morning"] else ["send"]

    async def send(self, state: State, runtime: Runtime[Run]) -> State:
        await self._send_once(state, state["answer"], runtime)
        return {"log": _log("send", "Send it", "code", state["answer"])}

    async def _send_once(self, state: State, text: str, runtime: Runtime[Run]) -> None:
        """Hostaway can't tell a repeated answer from a new one. So the desk first looks what is there. Perhaps a computer has died right
        after sending it, or Hostaway has said "error", and the answer went out all the same."""
        still_mine = (runtime.context or {}).get("still_mine")
        for pause in (0, 1, 4, 10):
            await self.hostaway.sleep(pause)
            there = await self.hostaway.messages(state["conversation"])
            if any(m["body"] == text and not m["isIncoming"] and m["id"] > state["covers"][-1] for m in there):
                return
            if still_mine and not await still_mine():
                raise TakenOver(state["conversation"])
            if await self.hostaway.send(state["conversation"], text, state["by"]):
                return
        raise ConnectionError("Hostaway takes no messages.")

    async def run_errands(self, state: State) -> State:
        plan, person, log = state["plan"], state["person"], []
        about = {"home": state["home"], "at": state["now"], "conversation": state["conversation"]}
        key = f"{state['conversation']}-{state['message']}"
        if plan["wake"]:
            # Whoever has just been woken needs the guest's own words, too.
            why = plan["wake"] if plan["danger"] == SILENT else f"{plan['wake']} They write: “{state['english']}”"
            await self.errands.wake({"key": key, "home": state["home"], "why": why, "at": state["now"]})
            log += _log("wake", "Wake Farah", "code", why)
        for number, line in enumerate(plan["morning"], 1):
            await self.errands.write_down(about | {"key": f"{key}-{number}", "guest": person["name"] or "a stranger", "about": line})
        if plan["morning"]:
            log += _log("list", "Write it on the morning list", "code", *plan["morning"])
        return {"log": log}

    @staticmethod
    def is_farah_awake(state: State) -> str:
        return "wait for Farah" if state["plan"]["wake"] else END

    async def wait_for_farah(self, state: State) -> State:
        """The run stops here, for minutes or for hours, and nothing has to stay in memory. Farah's answer wakes it up again."""
        says: str = interrupt({"wake": state["plan"]["wake"]})
        return {"farah": says, "log": _log("farah", "Farah answers", "code", says)}

    async def pass_on(self, state: State, runtime: Runtime[Run]) -> State:
        """Tells the guest what Farah said, in their language. If a number changes on the way, or if the AI forgets to translate, it gets a
        second try. After that, they get Farah's own words."""
        code, says = state["reading"]["language"], state["farah"]
        answer = says if check.is_in(says, code) else ""
        by = "code" if answer else "ai"
        tries = [("pass on", f"The guest wrote:\n{state['asked']}\n\nFarah says:\n{says}"), ("translate", says)]
        while tries and not answer:
            form, text = tries.pop(0)
            try:
                filled = await self.model.fill(form, prompt(form.replace(" ", "-")).format(language=_politely(code)), text, ANSWER)
            except Down:
                break
            said = check.tidy(filled["answer"])
            answer = said if check.is_in(said, code) and check.numbers(said) == check.numbers(says) else ""
        await self._send_once(state, answer or f"Farah: {says}", runtime)
        return {"log": _log("send", "Pass it on", by, answer or f"Farah: {says}")}


class TakenOver(Exception):
    """This computer was too slow, and another one has taken over the conversation."""


def _politely(code: str) -> str:
    """The language, and how it speaks to a guest. When the prompt named all three of these words, the AI answered in three languages."""
    word = {"de": "Sie", "fr": "vous", "es": "usted"}.get(code)
    return f"{LANGUAGES.get(code, 'English')}{f' (politely, with “{word}”)' if word else ''}"


def _in_british(text: str) -> str:
    return british(check.tidy(text)).replace("’", "'")


def _requests(requests: list[dict[str, Any]]) -> list[str]:
    return [f"Request {number}, about {one['about'] or 'their stay'}: {one['english']}" for number, one in enumerate(requests, 1)]


def _works(lock: dict[str, Any]) -> str:
    since = f" since {datetime.fromisoformat(lock['last_seen']):%H:%M}" if lock["last_seen"] else ""
    return f"no battery{since}" if not lock["battery"] else f"offline{since}" if not lock["online"] else "it works"


def _answer_in(notes: dict[str, dict[str, Any]], filled: dict[str, Any]) -> dict[str, Any] | None:
    """The note that comes closest, if the AI could also copy the words with which it answers the request. The closest one often doesn't.
    And if these words stand in another note than the one it names, then the words are right, and not the name. A laundry in town doesn't
    say whether the home has a washing machine."""
    if not filled["answers"]:
        return None
    if filled["about"] == HOME:
        notes = {about: note for about, note in notes.items() if note["listing"] != TOWN}
    named, copied = notes.get(filled["heading"]), {*re.findall(r"\w+", filled["says"].lower())}
    fits = {about: len(copied & {*re.findall(r"\w+", note["text"].lower())}) / max(1, len(copied)) for about, note in notes.items()}
    best = max(fits, key=lambda about: fits[about], default="")
    return notes[best] if fits.get(best, 0) >= 0.8 and fits.get(filled["heading"], 0) < 0.6 else named


def _hidden(about: str) -> str:
    """The AI has to know what a secret is about, or it hopes to find everything there. "How fast is the Wi-Fi?" isn't answered by it."""
    return f"{HIDDEN.get(about, 'this')}. A secret, only for guests during their stay"


def _named_in(note: dict[str, Any], house: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """ "Only on the roof terrace" is of no use at midnight if another note says that its door is locked by then. So what a note of the
    house book names is told, too. A heading of one word would be found in too many notes."""
    if note["listing"] == TOWN:
        return []
    others = (other for other in house.values() if " " in other["about"] and not other["secret"] and other["id"] != note["id"])
    return [other for other in others if other["about"].lower() in note["text"].lower()]


def _kinds_in_words(wishes: list[dict[str, Any]]) -> list[str]:
    lines = (", ".join([*wish["kinds"], *(f"already tried: {tried}" for tried in wish["tried"])]) for wish in wishes)
    return [f"{line[0].upper()}{line[1:]}." for line in lines]


def _what_counts(wishes: list[dict[str, Any]]) -> list[Any]:
    """The part of the sorting that makes a difference for what the desk does."""
    return [(wish["kinds"], wish["tried"] if Wish.GET_IN in wish["kinds"] else [], wish["another_home"]) for wish in wishes]


def _shown(notes: dict[str, dict[str, Any]]) -> list[str]:
    """The notes, as the AI gets to see them."""
    home = [f"- {about}: {note['text'] or _hidden(about)}" for about, note in notes.items() if note["listing"] != TOWN]
    town = [f"- {about}: {note['text']}" for about, note in notes.items() if note["listing"] == TOWN]
    return [*(["", "The house book:", *home] if home else []), *(["", "The town guide:", *town] if town else [])]


def _answers(wishes: list[dict[str, Any]], chosen: dict[str, dict[str, Any] | None]) -> list[str]:
    return [f"“{wishes[int(n)]['english']}” {note['about'] if note else 'None of them'}." for n, note in chosen.items()]


def _is_about_codes(wish: dict[str, Any]) -> bool:
    return bool({Wish.CODE, Wish.GET_IN} & {*wish["kinds"]} or CODES.search(wish["english"]))


def _got_a_code_before(state: State) -> bool:
    """A door code has six digits, and a key box has four."""
    return any(line.startswith("Desk:") and re.search(r"(?<!\d)(\d{4}|\d{6})(?!\d)", line) for line in state["earlier"])


def _kinds(state: State) -> set[str]:
    return {kind for wish in state["wishes"] for kind in wish["kinds"]}


def _clock(state: State) -> str:
    """Somebody who writes "tomorrow" at two in the morning means the morning that comes next."""
    now = datetime.fromisoformat(state["now"])
    morning = now + timedelta(days=1) if now.hour >= 12 else now
    return f"It is {day(state['now'])}, {now:%H:%M}. The next morning is {morning:%A} morning."


def _facts(state: State) -> Facts:
    """Everything that the desk has looked up so far."""
    found = state["found"]
    # What the book says about "the door" is about the front door, and no help for the one of the toilet.
    others = {n for n, wish in enumerate(state["wishes"]) if ANOTHER_DOOR.search(wish["english"])}
    noted = {int(n): notes for n, notes in found.get("chosen", {}).items()}
    fitting = {n: [note for note in notes if note["about"] != "Door" or n not in others] for n, notes in noted.items()}
    chosen = {n: notes for n, notes in fitting.items() if notes}
    return Facts(
        lock=found.get("lock", {}),
        headings=found.get("headings", {}) | {note["about"]: note["text"] for notes in chosen.values() for note in notes},
        chosen=chosen,
        message=state["english"],
        told=[line for line in state["earlier"] if line.startswith("Desk:")],
        verdicts={int(n): verdict for n, verdict in found.get("verdicts", {}).items()},
        home=state["home"],
        number=number_of(state["home"]),
        somebody_arrives=found.get("somebody_arrives", False),
        somebody_leaves=found.get("somebody_leaves", False),
    )


def _facts_to_pass_on(state: State) -> list[dict[str, Any]]:
    return [point for point in state["plan"]["points"] if point["tell"]]


def _to_write(state: State, language: str) -> str:
    """The writer never sees the guest's message alone. Next to every request stands what the desk says to it."""
    blocks = [_clock(state)]
    for number, point in enumerate(_facts_to_pass_on(state), 1):
        asks = f"Request {number}: {point['asks']}\n" if point["asks"] else ""
        blocks.append(f"{asks}Our answer: {' '.join(point['tell'])}")
    blocks.append(f"Write the lines in {language}.")
    if before := state.get("wrong"):
        blocks.append("\n".join([f"Your last answer was: {state['answer']}", "Write it again, and correct this:", *before]))
    return "\n\n".join(blocks)


def _about(person: Person, home: str) -> str:
    match person.standing:
        case Standing.GUEST:
            return f"{person.name}, guest in {home} until {day(person.ends)}. Paid."
        case Standing.EARLY:
            return f"{person.name} has booked {home}, but only from {day(person.begins)} on."
        case Standing.UNPAID:
            return f"{person.name} has booked {home}, but a payment is still open."
        case Standing.LEFT:
            return f"{person.name} was a guest in {home}. The stay ended on {day(person.ends)}."
        case _:
            return f"A stranger. The number isn't on a booking for {home}."
