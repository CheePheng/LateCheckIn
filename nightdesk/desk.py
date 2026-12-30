"""The night desk. A guest's message goes in, an answer comes out, and this is the whole way in between:

    who > danger, read > sort > look up > choose > (calendar) > decide > write > check > send, errands > wait for Farah > pass on

The AI only fills in small forms: is it danger, what do they want, what kind of request is it, which note answers it, and the answer in
their language. Everything else is code, and code decides. The state is saved after every step, so when a computer dies, another one
goes on with the next step.
"""

import asyncio
import operator
import re
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta
from typing import Annotated, Any, TypedDict

import yaml
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from nightdesk import check
from nightdesk.book import WORLD, Book, Note, british, is_elsewhere
from nightdesk.decide import BY_CALENDAR, Facts, Plan, decide, really
from nightdesk.errands import Doors, Errands
from nightdesk.forms import ANSWER, DANGER, LANGUAGES, READING, Danger, Wish, answers, choice, prompt, sorting
from nightdesk.hostaway import Hostaway
from nightdesk.model import Down, Model
from nightdesk.people import Person, Standing, day, in_malaysia, who
from nightdesk.vectors import Vectors

PREPARED: dict[str, dict[str, str]] = yaml.safe_load((WORLD.parent / "nightdesk" / "prepared.yaml").read_text("utf-8"))
SILENT = "the AI is silent"
DOOR_CODE = Note("code", 0, "Door code", "The code that opens the door of this home during their stay.")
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
SEARCHED = {Wish.QUESTION, Wish.CODE, Wish.BROKEN}


def _merge(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    return a | b


class State(TypedDict, total=False):
    conversation: int
    message: int  # the guest's message that woke the desk
    since: int  # the last one that the desk has answered before
    newest: int  # the last one that this answer covers
    listing: int
    home: str
    by: str  # sms or email
    now: str  # when they wrote. Not when the desk got around to it.
    earlier: list[str]
    asked: str
    person: dict[str, Any]
    danger: str
    reading: dict[str, Any]
    wishes: list[dict[str, Any]]
    found: Annotated[dict[str, Any], _merge]
    plan: dict[str, Any]
    answer: str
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
        graph.add_node("read", self.read)
        graph.add_node("sort", self.sort)
        graph.add_node("look up", self.look_up)
        graph.add_node("choose", self.choose)
        graph.add_node("calendar", self.calendar)
        graph.add_node("decide", self.decide)
        graph.add_node("write", self.write)
        graph.add_node("check", self.check)
        graph.add_node("send", self.send)
        graph.add_node("errands", self.run_errands)
        graph.add_node("wait for Farah", self.wait_for_farah)
        graph.add_node("pass on", self.pass_on)
        graph.add_edge(START, "who")
        graph.add_edge("who", "danger")
        graph.add_edge("who", "read")
        graph.add_edge(["danger", "read"], "sort")
        graph.add_edge("sort", "look up")
        graph.add_edge("look up", "choose")
        graph.add_conditional_edges("choose", self.what_next, ["calendar", "decide"])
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
        answered = [m["id"] for m in messages if not m["isIncoming"] and m["id"] < state["message"]]
        since = max([state.get("since", 0), *answered])
        new = [m for m in messages if m["isIncoming"] and m["id"] > since]
        now = in_malaysia(new[-1]["date"])
        person = who(booking, listing["id"], now)
        return {
            "newest": new[-1]["id"],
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
    def _conversation(state: State) -> str:
        before = ["What was written before:", *state["earlier"], ""] if state["earlier"] else []
        return "\n".join([f"The home they write about: {state['home']}", "", *before, "Their last message:", state["asked"]])

    async def is_it_danger(self, state: State) -> State:
        """Rule 1 has a step of its own. When one question asks for everything, danger is what gets lost."""
        try:
            seen = await self.model.fill("danger", prompt("danger"), self._conversation(state), DANGER)
        except Down:
            # Nobody has understood this message, so a person has to read it. It could be anything.
            return {"danger": SILENT, "log": _log("danger", "Is anybody in danger?", "ai", "The AI doesn't answer.")}
        lines = [seen["happens"], "No danger." if seen["danger"] == Danger.NONE else f"Yes: {seen['danger']}."]
        return {"danger": seen["danger"], "log": _log("danger", "Is anybody in danger?", "ai", *lines)}

    async def read(self, state: State) -> State:
        """Turns the message into sentences that make sense on their own, so that no later step has to know the whole conversation."""
        title = "What do they want?"
        try:
            reading = await self.model.fill("read", prompt("read"), self._conversation(state), READING)
        except Down:
            reading = {"language": check.spoken(state["asked"]) or "en", "requests": [], "silent": True}
            return {"reading": reading, "log": _log("read", title, "ai", "The AI doesn't answer.")}
        # Code knows a language by its most common words. Only where that isn't clear does the AI's opinion count.
        reading |= {"language": check.spoken(state["asked"]) or reading["language"]}
        reading["requests"] = [one | {"english": british(one["english"]), "about": british(one["about"])} for one in reading["requests"]]
        return {"reading": reading, "log": _log("read", title, "ai", *(one["english"] for one in reading["requests"]))}

    async def sort(self, state: State) -> State:
        requests = state["reading"]["requests"]
        if state["danger"] != Danger.NONE or not requests:
            return {"wishes": []}
        asked = "\n".join(f"Request {number}, about {one['about']}: {one['english']}" for number, one in enumerate(requests, 1))
        question = f"They are writing about their home: {state['home']}\n\n{asked}"
        try:
            filled = (await self.model.fill("sort", prompt("sort"), question, sorting(len(requests))))["requests"]
        except Down:
            filled = [{"kinds": [Wish.OTHER.value], "tried": [], "another_home": False} for _ in requests]
        wishes = [really(one | kind) for one, kind in zip(requests, filled, strict=True)]
        for wish in wishes:
            says = wish["another_home"]
            wish["another_home"] = is_elsewhere(state["asked"], wish["english"], state["home"], _is_about_codes(wish), says)
        lines = [", ".join([*wish["kinds"], *(f"already tried: {tried}" for tried in wish["tried"])]) for wish in wishes]
        return {"wishes": wishes, "log": _log("sort", "What kind of request is it?", "ai", *(f"{x[0].upper()}{x[1:]}." for x in lines))}

    async def look_up(self, state: State) -> State:
        """Only what this message needs, all of it at the same time."""
        kinds, person = _kinds(state), state["person"]
        if not kinds:
            return {"found": {}}
        guest = person["standing"] == Standing.GUEST
        nothing: asyncio.Future[State] = asyncio.get_running_loop().create_future()
        nothing.set_result({"found": {}, "log": []})
        needs_lock = guest and (kinds & {Wish.GET_IN, Wish.CODE} or _got_a_code_before(state))
        lock, book = await asyncio.gather(self._lock(state) if needs_lock else nothing, self._in_the_book(state))
        lines = [*lock["log"], *book["log"]]
        return {"found": lock["found"] | book["found"], "log": _log("look", "Look it up", "code", *lines) if lines else []}

    async def _lock(self, state: State) -> Any:
        lock = await self.doors.lock(state["listing"])
        since = f" since {datetime.fromisoformat(lock['last_seen']):%H:%M}" if lock["last_seen"] else ""
        says = f"no battery{since}" if not lock["battery"] else f"offline{since}" if not lock["online"] else "it works"
        return {"found": {"lock": lock}, "log": [f"The lock of the door: {says}."]}

    async def _in_the_book(self, state: State) -> Any:
        """Two ways into the books: by heading where code knows what it needs, and by meaning for everything else."""
        guest, stranger = state["person"]["standing"] == Standing.GUEST, state["person"]["standing"] == Standing.STRANGER
        wishes, listing = state["wishes"], None if stranger else state["listing"]
        wanted = {heading for kind in _kinds(state) for heading in HEADINGS.get(kind, ())}
        if guest and _got_a_code_before(state):
            wanted |= {"Door", "Key box"}
        notes = [await self.book.heading(listing, about, secrets=guest) for about in sorted(wanted)]
        headings = {note.about: note.text for note in notes if note and note.text}
        # Somebody who has left and writes about "something else" misses a jacket. No note says where it is.
        staying = {Wish.OTHER} if guest or state["person"]["standing"] in (Standing.EARLY, Standing.UNPAID) else set()
        searched = [
            n for n, wish in enumerate(wishes) if {*wish["kinds"]} & (SEARCHED | staying) and (stranger or not wish["another_home"])
        ]
        near: dict[str, list[dict[str, Any]]] = {}
        if searched:
            vectors = await self.vectors.of([f"{wishes[n]['about']}: {wishes[n]['english']}" for n in searched])
            for n, found in zip(searched, await self.book.search(listing, vectors, secrets=guest), strict=True):
                asks_for_code = guest and Wish.CODE in wishes[n]["kinds"]
                near[str(n)] = [note.as_dict() for note in [*([DOOR_CODE] if asks_for_code else []), *found]]
        lines = [f"By heading: {', '.join(headings)}."] if headings else []
        lines += [f"Closest to “{wishes[int(n)]['english']}” {', '.join(note['about'] for note in found)}." for n, found in near.items()]
        return {"found": {"headings": headings, "near": near}, "log": lines}

    async def choose(self, state: State) -> State:
        """One question for every request, all of them at the same time."""
        near: dict[str, list[dict[str, Any]]] = state["found"].get("near", {})
        if not near:
            return {"found": {"chosen": {}}}
        wishes = [state["wishes"][int(n)] for n in near]
        notes = await asyncio.gather(*(self._which_notes(state, wish, notes) for wish, notes in zip(wishes, near.values(), strict=True)))
        chosen = dict(zip(near, notes, strict=True))
        lines = [
            f"“{wish['english']}” {', '.join(note['about'] for note in found) or 'None of them'}."
            for wish, found in zip(wishes, chosen.values(), strict=True)
        ]
        return {"found": {"chosen": chosen}, "log": _log("choose", "Which note answers it?", "ai", *lines)}

    async def _which_notes(self, state: State, wish: dict[str, Any], notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        by_id = {note["id"]: note for note in notes}
        shown = [f"{id} | {note['about']}: {note['text'] or 'a secret, only for guests during their stay'}" for id, note in by_id.items()]
        question = "\n".join([_clock(state), "", f"The request, about {wish['about']}: {wish['english']}", "", "The notes:", *shown])
        try:
            filled = await self.model.fill("choose", prompt("choose"), question, choice([*by_id]))
        except Down:
            return []
        return [by_id[id] for id in dict.fromkeys(filled["notes"])]

    @staticmethod
    def what_next(state: State) -> str:
        """Whoever wants to stay longer or come earlier needs a look into the calendar."""
        kinds = _kinds(state)
        headings = {notes[0]["about"] for notes in state["found"]["chosen"].values() if notes}
        booked = state["person"]["standing"] in (Standing.GUEST, Standing.EARLY, Standing.UNPAID)
        return "calendar" if booked and (kinds & {*BY_CALENDAR.values()} or headings & {*BY_CALENDAR}) else "decide"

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
        found, person = state["found"], Person.from_dict(state["person"])
        chosen = {int(n): notes for n, notes in found.get("chosen", {}).items()}
        facts = Facts(
            lock=found.get("lock", {}),
            headings=found.get("headings", {}) | {note["about"]: note["text"] for notes in chosen.values() for note in notes},
            chosen=chosen,
            told=[line for line in state["earlier"] if line.startswith("Desk:")],
            somebody_arrives=found.get("somebody_arrives", False),
            somebody_leaves=found.get("somebody_leaves", False),
        )
        if state["danger"] == SILENT or (state["danger"] == Danger.NONE and state["reading"].get("silent")):
            plan = Plan(wake=f"The AI is down, and somebody has to read this: {state['asked']}", danger=SILENT)
            plan.because.append("Nobody has understood the message, and it could be an emergency. So Farah is woken to read it.")
        else:
            plan = decide(person, state["danger"], state["wishes"], facts)
        return {"plan": plan.as_dict(), "log": _log("decide", "Decide", "code", *plan.because)}

    async def write(self, state: State) -> State:
        plan, code = state["plan"], state["reading"]["language"]
        if plan["danger"]:
            texts, farah = PREPARED[plan["danger"]], PREPARED["farah"]
            answer = texts.get(code, texts["en"]).format(farah=farah.get(code, farah["en"]))
            return {
                "answer": answer,
                "log": _log("write", "Write the answer", "code", "This answer was ready long before tonight. No AI writes it."),
            }
        language, before = LANGUAGES.get(code, "English"), state.get("wrong", [])
        # The writer never sees the guest's message alone. Next to every request stands what the desk says to it.
        blocks = [_clock(state)]
        for number, point in enumerate(plan["points"], 1):
            asks = f"Request {number}: {point['asks']}\n" if point["asks"] else ""
            blocks.append(f"{asks}Our answer: {' '.join(point['tell'])}")
        blocks.append(f"Write the lines in {language}.")
        if before:
            blocks.append("\n".join([f"Your last answer was: {state['answer']}", "Write it again, and correct this:", *before]))
        try:
            form = answers(len(plan["points"]))
            filled = await self.model.fill("write", prompt("write").format(language=language), "\n\n".join(blocks), form)
        except Down:
            return {
                "answer": _plainly(plan),
                "tries": 9,
                "log": _log("write", "Write the answer", "code", "In plain sentences, without AI."),
            }
        title = "Write it again" if before else "Write the answer"
        return {"answer": check.tidy(" ".join(filled["lines"])), "log": _log("write", title, "ai", f"In {language}.")}

    async def check(self, state: State) -> State:
        """Code reads every answer before a guest does. The AI may correct itself twice. After that, the plain sentences go out."""
        title, plan, tries = "Check it before it goes out", state["plan"], state.get("tries", 0) + 1
        if plan["danger"] or tries > 9:
            return {"wrong": [], "tries": tries}
        wrong = check.problems(state["answer"], plan, state["reading"]["language"], f"{state['asked']} {_clock(state)}")
        if not wrong:
            good = "Every number in it comes from the books or the booking, and nothing is missing."
            return {"wrong": [], "tries": tries, "log": _log("check", title, "code", good)}
        if tries < 3:
            return {"wrong": wrong, "tries": tries, "log": _log("check", title, "code", "Stopped.", *wrong)}
        last = "Stopped again. The guest gets the facts in plain sentences instead."
        return {"wrong": [], "tries": tries, "answer": _plainly(plan), "log": _log("check", title, "code", last, *wrong)}

    @staticmethod
    def is_it_right(state: State) -> list[str]:
        if state["wrong"]:
            return ["write"]
        return ["send", "errands"] if state["plan"]["wake"] or state["plan"]["morning"] else ["send"]

    async def send(self, state: State, runtime: Runtime[Run]) -> State:
        await self._send_once(state, state["answer"], runtime)
        return {"log": _log("send", "Send it", "code", state["answer"])}

    async def _send_once(self, state: State, text: str, runtime: Runtime[Run]) -> None:
        """Hostaway can't tell a repeated answer from a new one. So whoever takes over from a dead computer first looks what is there."""
        there = await self.hostaway.messages(state["conversation"])
        if any(m["body"] == text and not m["isIncoming"] and m["id"] > state["newest"] for m in there):
            return
        still_mine = (runtime.context or {}).get("still_mine")
        if still_mine and not await still_mine():
            raise TakenOver(state["conversation"])
        await self.hostaway.send(state["conversation"], text, state["by"])

    async def run_errands(self, state: State) -> State:
        plan, person, log = state["plan"], state["person"], []
        about = {"home": state["home"], "at": state["now"], "conversation": state["conversation"]}
        key = f"{state['conversation']}-{state['message']}"
        if plan["wake"]:
            # Whoever has just been woken needs the guest's own words, too.
            said = " ".join(one["english"] for one in state["reading"]["requests"])
            why = f"{plan['wake']} They write: “{said}”" if said else plan["wake"]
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
        """Tells the guest what Farah said, in their language. If a number changes on the way, they get Farah's own words."""
        language, says = LANGUAGES.get(state["reading"]["language"], "English"), state["farah"]
        try:
            text = f"The guest wrote:\n{state['asked']}\n\nFarah says:\n{says}"
            filled = await self.model.fill("pass on", prompt("pass-on").format(language=language), text, ANSWER)
            answer = check.tidy(filled["answer"])
        except Down:
            answer = says
        if check.numbers(answer) != check.numbers(says):
            answer = f"Farah: {says}"
        await self._send_once(state, answer, runtime)
        return {"log": _log("send", "Pass it on", "ai", answer)}


class TakenOver(Exception):
    """This computer was too slow, and another one has taken over the conversation."""


def _is_about_codes(wish: dict[str, Any]) -> bool:
    return bool({Wish.CODE, Wish.GET_IN} & {*wish["kinds"]})


def _got_a_code_before(state: State) -> bool:
    """A door code has six digits, and a key box has four."""
    return any(line.startswith("Desk:") and re.search(r"\b(\d{4}|\d{6})\b", line) for line in state["earlier"])


def _kinds(state: State) -> set[str]:
    return {kind for wish in state["wishes"] for kind in wish["kinds"]}


def _clock(state: State) -> str:
    """Somebody who writes "tomorrow" at two in the morning means the morning that comes next."""
    now = datetime.fromisoformat(state["now"])
    morning = now + timedelta(days=1) if now.hour >= 12 else now
    return f"It is {day(state['now'])}, {now:%H:%M}. The next morning is {morning:%A} morning."


def _plainly(plan: dict[str, Any]) -> str:
    return " ".join(sentence for point in plan["points"] for sentence in point["tell"])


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
