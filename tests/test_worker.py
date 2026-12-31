"""Workers that share one Redis. Some of them die, some fall asleep, and every guest still gets exactly one answer."""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from itertools import pairwise
from typing import Any

import fakeredis
import httpx
import pytest

from nightdesk.errands import N8n
from nightdesk.memory import RedisMemory
from nightdesk.pocket import Pocket
from nightdesk.settings import SharedTurns
from nightdesk.worker import JOBS, WORKERS, Worker
from tests.pretend import Pretend, Words, reading, wish

GUESTS = {1: 5101, 2: 5103, 7: 5113}


class Office:
    """A desk, a Redis, and as many workers as a test wants."""

    def __init__(self, desk: Pocket) -> None:
        self.desk, self.redis = desk, desk.memory.redis  # type: ignore[attr-defined]
        self.running: list[asyncio.Task[None]] = []

    def hire(self, **more: Any) -> Worker:
        worker = Worker(self.redis, self.desk.graph, self.desk.notebook, alive_every=0.05, silent_for=0.3, **more)
        self.running.append(asyncio.create_task(worker.run()))
        return worker

    async def fire(self) -> None:
        worker = self.running.pop()
        worker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await worker
        await asyncio.sleep(0.05)  # Its last question to Redis was still open, and would swallow the next job.

    async def note(self, conversation: int, message: int, **more: str) -> None:
        await self.redis.xadd(JOBS, {"conversation": conversation, "message": message, **more})

    async def all_done(self) -> None:
        async with asyncio.timeout(20):
            while await self.redis.xlen(JOBS):
                await asyncio.sleep(0.05)


@pytest.fixture
async def office() -> AsyncIterator[Office]:
    ai = Pretend(reading(wish("can't get in", tried=["key box"]), wish("something is broken", "The kettle is broken.")))
    async with Pocket(ai, Words(), RedisMemory(fakeredis.FakeAsyncRedis())) as desk:
        place = Office(desk)
        yield place
        while place.running:
            await place.fire()


async def test_a_message_that_is_announced_twice_gets_one_answer(office: Office) -> None:
    conversation = office.desk.begin({"home": 7, "from": 5113, "at": "02:14"})
    message = office.desk.guest_writes(conversation, "We can't get in.", "02:14")
    office.hire(), office.hire()
    await asyncio.gather(*(office.note(conversation, message) for _ in range(5)))
    await office.all_done()
    assert len(office.desk.replies(conversation, message)) == 1
    assert len(office.desk.notebook.calls) == 1


async def test_farahs_answer_is_passed_on_once(office: Office) -> None:
    conversation = office.desk.begin({"home": 7, "from": 5113, "at": "02:14"})
    message = office.desk.guest_writes(conversation, "We can't get in.", "02:14")
    office.hire(), office.hire()
    await office.note(conversation, message)
    await office.all_done()
    for _ in range(3):
        await office.note(conversation, message, farah="I'm on my way.")
    await office.all_done()
    assert office.desk.replies(conversation, message)[1:] == ["I'm on my way."]


async def test_a_message_that_comes_while_the_desk_is_writing_gets_its_own_answer(office: Office) -> None:
    conversation = office.desk.begin({"home": 7, "from": 5113, "at": "02:14"})
    first = office.desk.guest_writes(conversation, "We can't get in.", "02:14")
    write = office.desk.graph.nodes["write"].bound
    original, second = write.afunc, 0  # type: ignore[attr-defined]

    async def slowly(state: Any) -> Any:
        nonlocal second
        if not second:
            second = office.desk.guest_writes(conversation, "And it's raining! Can we get money back?", "02:15")
            office.desk.model.read = reading(wish("money", "They want money back."))  # type: ignore[attr-defined]
            await office.note(conversation, second)
        return await original(state)

    write.afunc = slowly  # type: ignore[attr-defined]
    office.hire(), office.hire()
    await office.note(conversation, first)
    await office.all_done()
    one, two = office.desk.replies(conversation, first)
    assert "Farah, who is on duty" in one and "money" in two


@pytest.mark.parametrize("step", ["read", "write", "send", "errands"])
async def test_a_worker_that_falls_silent_is_replaced(office: Office, step: str) -> None:
    """The first worker stops at a step for ever, and its signs of life stop, too. That is what a power cut looks like from outside."""
    node = office.desk.graph.nodes[step].bound
    original, stuck = node.afunc, asyncio.Event()  # type: ignore[attr-defined]

    async def power_cut(*args: Any, **more: Any) -> Any:
        if not stuck.is_set():
            stuck.set()
            for task in asyncio.all_tasks():
                if "give_signs_of_life" in repr(task.get_coro()):
                    task.cancel()
            await asyncio.Event().wait()
        return await original(*args, **more)

    node.afunc = power_cut  # type: ignore[attr-defined]
    scenes = [(office.desk.begin({"home": home, "from": guest, "at": "02:14"})) for home, guest in GUESTS.items()]
    messages = [(number, office.desk.guest_writes(number, "We can't get in.", "02:14")) for number in scenes]
    office.hire(hands=1)
    await office.note(*messages[0])
    await stuck.wait()
    office.hire(hands=1)
    for conversation, message in messages[1:]:
        await office.note(conversation, message)
    await office.all_done()
    assert [len(office.desk.replies(*message)) for message in messages] == [1, 1, 1]
    assert len(office.desk.notebook.calls) == 3
    assert (await office.redis.xpending(JOBS, WORKERS))["pending"] == 0


async def test_a_power_cut_between_two_steps_loses_nobody() -> None:
    """What a step has found out is saved, but not yet that the step is done. LangGraph then names no next step, as if all were finished.

    The guest has written twice, and gets one answer for both. Nobody may answer the second message once more, either.
    """

    async def night(cut: int) -> tuple[int, int, list[str]]:
        ai, memory, saved = Pretend(reading(wish("can't get in", tried=["key box"]))), RedisMemory(fakeredis.FakeAsyncRedis()), 0
        save = memory.aput

        async def aput(*args: Any) -> Any:
            nonlocal saved
            saved += 1
            if saved == cut:
                raise ConnectionError("The plug is out.")
            return await save(*args)

        memory.aput = aput  # type: ignore[assignment]
        async with Pocket(ai, Words(), memory) as desk:
            place = Office(desk)
            conversation = desk.begin({"home": 7, "from": 5113, "at": "02:14"})
            messages = [desk.guest_writes(conversation, text, "02:14") for text in ("We can't get in.", "Hello??")]
            place.hire()
            for message in messages:
                await place.note(conversation, message)
            await place.all_done()
            for call in desk.notebook.calls.values():
                await place.note(*map(int, call["key"].split("-")), farah="I'm on my way.")
            await place.all_done()
            await place.fire()
            return saved, len(desk.notebook.calls), desk.replies(conversation, messages[0])

    steps, _, replies = await night(0)
    assert replies[1:] == ["I'm on my way."]
    for cut, (_, calls, got) in enumerate(await asyncio.gather(*(night(cut) for cut in range(1, steps + 1))), 1):
        assert (calls, got) == (1, replies), f"The plug was out when step {cut} of {steps} was saved."


class Wire(fakeredis.FakeAsyncRedis):
    """What connects one worker with Redis. It is cut right before one of its commands, and nothing gets through any more."""

    def __init__(self, server: fakeredis.FakeServer, cut_before: int) -> None:
        super().__init__(server=server)
        self.commands, self.cut_before, self.cut = 0, cut_before, asyncio.Event()

    def _one_more(self) -> None:
        self.commands += 1
        if self.cut_before and self.commands >= self.cut_before:
            self.cut.set()
            raise ConnectionError("The plug is out.")

    async def execute_command(self, *args: Any, **options: Any) -> Any:
        self._one_more()
        return await super().execute_command(*args, **options)

    def pipeline(self, *args: Any, **options: Any) -> Any:
        together = super().pipeline(*args, **options)
        execute = together.execute

        async def all_or_nothing(*args: Any, **options: Any) -> Any:
            self._one_more()
            return await execute(*args, **options)

        together.execute = all_or_nothing
        return together


async def test_the_plug_can_be_pulled_between_any_two_commands() -> None:
    """A whole night, in which workers were killed all the time, has found this: one of them died while it saved what a step had found out.
    A third of it was there, and that counted as a whole step. No other step came after it, and the guest never got an answer.

    The guest writes twice in a row and gets one answer for both, and later the one from Farah."""

    async def night(cut_before: int) -> tuple[int, int, list[str]]:
        server, ai = fakeredis.FakeServer(), Pretend(reading(wish("can't get in", tried=["key box"])))
        wire = Wire(server, cut_before)
        first, second = (Pocket(ai, Words(), RedisMemory(redis)) for redis in (wire, fakeredis.FakeAsyncRedis(server=server)))
        async with first, second:
            second.hostaway.conversations, second.hostaway.messages = first.hostaway.conversations, first.hostaway.messages
            second.notebook.calls = first.notebook.calls
            place = Office(second)
            conversation = second.begin({"home": 7, "from": 5113, "at": "02:14"})
            message, again = (second.guest_writes(conversation, text, "02:14") for text in ("We can't get in.", "Hello??"))
            for one in (message, again):
                await place.note(conversation, one)
            dies = asyncio.create_task(Worker(wire, first.graph, first.notebook, hands=1, alive_every=60, silent_for=0.3).run())
            for farah in (False, True):
                if farah:
                    [call] = second.notebook.calls
                    await place.note(*map(int, call.split("-")), farah="I'm on my way.")
                while await place.redis.xlen(JOBS) and not wire.cut.is_set():
                    await asyncio.sleep(0.01)
                if wire.cut.is_set() and not place.running:
                    place.hire(hands=1)
                await place.all_done()
            commands = wire.commands
            dies.cancel()
            await asyncio.gather(dies, return_exceptions=True)
            while place.running:
                await place.fire()
            return commands, len(second.notebook.calls), second.replies(conversation, message)

    commands, _, replies = await night(0)
    assert replies[1:] == ["I'm on my way."] and commands > 50
    room = asyncio.Semaphore(8)

    async def in_turn(cut_before: int) -> tuple[int, int, list[str]]:
        async with room:
            return await night(cut_before)

    for cut, (_, calls, got) in enumerate(await asyncio.gather(*(in_turn(cut) for cut in range(1, commands + 1))), 1):
        assert (calls, got) == (1, replies), f"The plug was out before command {cut} of {commands}."


async def test_an_answer_that_a_dead_worker_owes_comes_first(office: Office) -> None:
    """The guest writes again, and that message is picked up before anybody has noticed that the first worker is dead."""
    conversation = office.desk.begin({"home": 7, "from": 5113, "at": "02:14"})
    first = office.desk.guest_writes(conversation, "We can't get in.", "02:14")
    write = office.desk.graph.nodes["write"].bound
    original, dead = write.afunc, asyncio.Event()  # type: ignore[attr-defined]

    async def power_cut(state: Any) -> Any:
        if not dead.is_set():
            dead.set()
            await asyncio.Event().wait()
        return await original(state)

    write.afunc = power_cut  # type: ignore[attr-defined]
    office.hire()
    await office.note(conversation, first)
    await dead.wait()
    await office.fire()
    second = office.desk.guest_writes(conversation, "And it's raining! Can we get money back?", "02:16")
    office.desk.model.read = reading(wish("money", "They want money back."))  # type: ignore[attr-defined]
    await office.note(conversation, second)
    office.hire(hands=1)
    await office.all_done()
    one, two = office.desk.replies(conversation, first)
    assert "Farah, who is on duty" in one and "money" in two
    assert [*office.desk.notebook.calls] == [f"{conversation}-{first}"]


async def test_a_message_that_is_announced_late_is_not_forgotten(office: Office) -> None:
    """It came while the desk was writing, so it stands above that answer. And when it is announced at last, a newer one has its answer."""
    conversation = office.desk.begin({"home": 7, "from": 5113, "at": "02:14"})
    first = office.desk.guest_writes(conversation, "We can't get in.", "02:14")
    write = office.desk.graph.nodes["write"].bound
    original, late = write.afunc, list[int]()  # type: ignore[attr-defined]

    async def slowly(state: Any) -> Any:
        if not late:
            late.append(office.desk.guest_writes(conversation, "And can we get money back?", "02:15"))
        return await original(state)

    write.afunc = slowly  # type: ignore[attr-defined]
    office.hire()
    await office.note(conversation, first)
    await office.all_done()
    newest = office.desk.guest_writes(conversation, "Is anybody there?", "02:20")
    office.desk.model.read = reading(wish("asks who is writing", "Is a person there?"))  # type: ignore[attr-defined]
    await office.note(conversation, newest)
    await office.all_done()
    assert len(office.desk.replies(conversation, first)) == 2
    office.desk.model.read = reading(wish("money", "They want money back."))  # type: ignore[attr-defined]
    for number in (*late, *late, newest, first):
        await office.note(conversation, number)
        await office.all_done()
    *_, last = replies = office.desk.replies(conversation, first)
    assert len(replies) == 3 and "money" in last


async def test_farah_is_heard_even_if_the_worker_that_called_her_is_dead(office: Office) -> None:
    conversation = office.desk.begin({"home": 7, "from": 5113, "at": "02:14"})
    message = office.desk.guest_writes(conversation, "We can't get in.", "02:14")
    send = office.desk.graph.nodes["send"].bound
    original, dead = send.afunc, asyncio.Event()  # type: ignore[attr-defined]

    async def power_cut(*args: Any, **more: Any) -> Any:
        if not dead.is_set():
            while not office.desk.notebook.calls:
                await asyncio.sleep(0.01)
            dead.set()
            await asyncio.Event().wait()
        return await original(*args, **more)

    send.afunc = power_cut  # type: ignore[attr-defined]
    office.hire()
    await office.note(conversation, message)
    await dead.wait()
    await office.fire()
    await office.note(conversation, message, farah="I'm on my way.")
    office.hire(hands=1)  # so it takes Farah's answer first, and what the dead worker has left behind only after that
    await office.all_done()
    assert office.desk.replies(conversation, message)[1:] == ["I'm on my way."]


async def test_a_slow_worker_that_was_replaced_does_not_answer_again(office: Office) -> None:
    """It wasn't dead, only frozen, and it wakes up with an answer in its hand."""
    conversation = office.desk.begin({"home": 7, "from": 5113, "at": "02:14"})
    message = office.desk.guest_writes(conversation, "We can't get in.", "02:14")
    messages, frozen, thaw = office.desk.graph.nodes["send"].bound, asyncio.Event(), asyncio.Event()
    original = messages.afunc  # type: ignore[attr-defined]

    async def freeze(state: Any, runtime: Any) -> Any:
        if frozen.is_set():
            return await original(state, runtime)
        frozen.set()
        mine = runtime.context["still_mine"]

        async def after_the_frost() -> bool:
            for task in asyncio.all_tasks():
                if "give_signs_of_life" in repr(task.get_coro()):
                    task.cancel()
            await thaw.wait()
            return bool(await mine())

        runtime.context["still_mine"] = after_the_frost
        return await original(state, runtime)

    messages.afunc = freeze  # type: ignore[attr-defined]
    office.hire(hands=1)
    await office.note(conversation, message)
    await frozen.wait()
    office.hire(hands=1)
    await office.all_done()
    thaw.set()
    await asyncio.sleep(0.5)
    assert len(office.desk.replies(conversation, message)) == 1


async def test_when_nothing_works_for_a_minute_a_person_hears_of_it(office: Office) -> None:
    conversation = office.desk.begin({"home": 7, "from": 5113, "at": "02:14"})
    message = office.desk.guest_writes(conversation, "We can't get in.", "02:14")
    node, tries = office.desk.graph.nodes["who"].bound, 0

    async def broken(_: Any) -> Any:
        nonlocal tries
        tries += 1
        raise RuntimeError("Hostaway is down")

    node.afunc = broken  # type: ignore[attr-defined]
    office.hire(), office.hire()
    await office.note(conversation, message)
    async with asyncio.timeout(15):
        while tries < 7:
            await asyncio.sleep(0.05)
    assert [call["why"] for call in office.desk.notebook.calls.values()] == ["The desk can't answer a guest. Please look into Hostaway."]
    assert await office.redis.xlen(JOBS) == 1


async def test_a_message_that_takes_down_every_worker_ends_up_with_a_person(office: Office) -> None:
    conversation = office.desk.begin({"home": 7, "from": 5113, "at": "02:14"})
    message = office.desk.guest_writes(conversation, "We can't get in.", "02:14")
    touched = asyncio.Event()

    async def deadly(_: Any) -> Any:
        touched.set()
        await asyncio.Event().wait()

    office.desk.graph.nodes["who"].bound.afunc = deadly  # type: ignore[attr-defined]
    await office.note(conversation, message)
    for dead in range(7):
        assert len(office.desk.notebook.calls) == 0, dead
        office.hire()
        async with asyncio.timeout(5):
            await touched.wait()
        touched.clear()
        await office.fire()
    assert [call["why"] for call in office.desk.notebook.calls.values()] == ["The desk can't answer a guest. Please look into Hostaway."]


async def test_an_errand_only_counts_if_it_is_done() -> None:
    """n8n also says "200" when its workflow ends too early, for example because nobody is on duty. And while it is starting."""
    starting = httpx.Response(200, text="n8n is starting up. Please wait")
    answers = [httpx.Response(200), httpx.ConnectError("n8n starts again"), starting, httpx.Response(202, json={"ringing": "the owner"})]

    async def n8n(_: httpx.Request) -> httpx.Response:
        if isinstance(answer := answers.pop(0) if answers else starting, Exception):
            raise answer
        return answer

    async def no_time(_: Any) -> None: ...

    async with httpx.AsyncClient(base_url="http://n8n", transport=httpx.MockTransport(n8n)) as http:
        errands = N8n(http, no_time, no_time)
        await errands.wake({"key": "1-2"})
        assert not answers
        with pytest.raises(ConnectionError):
            await errands.wake({"key": "1-2"})
        answers += [starting, httpx.Response(200, json={"written_down": True})]
        await errands.write_down({"key": "1-2-1"})
        assert not answers
        with pytest.raises(ConnectionError):
            await errands.write_down({"key": "1-2-1"})


async def test_workers_take_turns_with_their_errands() -> None:
    """Otherwise Airtable closes, and everybody who has waited for it to open again closes it once more."""
    redis, clock, calls = fakeredis.FakeAsyncRedis(), asyncio.get_running_loop().time, list[tuple[str, float]]()

    async def n8n(request: httpx.Request) -> httpx.Response:
        calls.append((request.url.path.strip("/"), clock()))
        return httpx.Response(500 if len(calls) < 4 else 200, json={"ringing": "Farah", "written_down": True})

    async def no_time(_: float) -> None: ...

    async with httpx.AsyncClient(base_url="http://n8n", transport=httpx.MockTransport(n8n)) as http:
        two = [N8n(http, SharedTurns(redis, second=0.1).wait, no_time) for _ in range(2)]
        lines = [worker.write_down({"key": str(line)}) for worker in two for line in range(8)]
        await asyncio.gather(*lines, *(worker.wake({"key": "gas"}) for worker in two))
    assert len(calls) == 16 + 2 + 3
    for (errand, at), (_, after) in pairwise(calls):
        assert after - at > 0.1 * SharedTurns.SECONDS[errand] - 0.02
    assert "wake" not in [errand for errand, _ in calls[-5:]], "A call waited behind the whole list."
