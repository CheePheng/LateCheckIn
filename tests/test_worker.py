"""Workers that share one Redis. Some of them die, some fall asleep, and every guest still gets exactly one answer."""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from typing import Any

import fakeredis
import pytest

from nightdesk.memory import RedisMemory
from nightdesk.pocket import Pocket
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
        for task in place.running:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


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
