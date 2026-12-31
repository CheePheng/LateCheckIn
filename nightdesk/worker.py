"""A worker takes guests' messages from Redis and lets the desk answer them. Start as many as you like, and pull the plug on any of them.

A job stays on the list until it is done. As long as a worker lives, it says so every two seconds. When it has been silent for ten,
another one takes the job and goes on with the last step that was saved.
"""

import asyncio
import contextlib
import logging
import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from functools import partial
from typing import Any, cast

from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot
from redis.asyncio import Redis
from redis.asyncio.lock import Lock
from redis.exceptions import LockError, ResponseError

from nightdesk.errands import Errands
from nightdesk.memory import TWO_DAYS

JOBS, WORKERS, FAILED, TAKEN_OVER = "desk:jobs", "workers", "desk:failed", "desk:taken-over"
BEGUN, COVERED = "desk:begun", "desk:covered"  # the last run of every conversation, and the messages that have an answer
Job = tuple[bytes, dict[bytes, bytes]]
StillMine = Callable[[], Awaitable[bool]]
log = logging.getLogger("nightdesk")


def _waits_for_farah(saved: StateSnapshot) -> bool:
    return any(task.interrupts for task in saved.tasks)


class Worker:
    def __init__(
        self,
        redis: Redis,
        graph: CompiledStateGraph[Any, Any, Any, Any],
        errands: Errands,
        name: str = "",
        hands: int = 4,
        alive_every: float = 2,
        silent_for: float = 10,
    ) -> None:
        self.redis, self.graph, self.errands = redis, graph, errands
        self.name = name or f"{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self.hands, self.alive_every, self.silent_for = hands, alive_every, silent_for

    async def run(self) -> None:
        with contextlib.suppress(ResponseError):  # another worker has made the group already
            await self.redis.xgroup_create(JOBS, WORKERS, id="0", mkstream=True)
        async with asyncio.TaskGroup() as group:
            for _ in range(self.hands):
                group.create_task(self._work())

    async def _work(self) -> None:
        while True:
            if job := await self.next_job():
                await self.do(job)

    async def next_job(self) -> Job | None:
        """First what a dead worker has left behind, and then something new."""
        _, left, *_ = await self.redis.xautoclaim(JOBS, WORKERS, self.name, int(self.silent_for * 1000), "0-0", count=1)
        if left:
            await self.redis.incr(TAKEN_OVER)
            await self._does_it_ever_end(*left[0])
            return left[0]  # type: ignore[no-any-return]
        new: Any = await self.redis.xreadgroup(WORKERS, self.name, {JOBS: ">"}, count=1, block=int(self.silent_for * 50))
        return new[0][1][0] if new else None

    async def _does_it_ever_end(self, number: bytes, content: dict[bytes, bytes]) -> None:
        """A job that fails, or whose worker dies, is taken over ten seconds later. After a minute of that a person has to know."""
        if await self.redis.hincrby(FAILED, number.decode(), 1) >= 6:  # The same key never rings twice.
            key = f"{content[b'conversation'].decode()}-{content[b'message'].decode()}-stuck"
            call = {"key": key, "home": "", "why": "The desk can't answer a guest. Please look into Hostaway.", "at": ""}
            try:
                await self.errands.wake(call)
            except Exception as error:
                log.warning("Nobody could be called about conversation %s: %r", content[b"conversation"].decode(), error)

    async def do(self, job: Job) -> None:
        number, content = job
        try:
            async with self._alone_with(number, int(content[b"conversation"])) as still_mine:
                await self._answer(content, still_mine)
            async with self.redis.pipeline(transaction=True) as together:
                together.xack(JOBS, WORKERS, number)
                together.xdel(JOBS, number)
                together.hdel(FAILED, number.decode())
                await together.execute()
        except Exception as error:
            # The job stays on the list, and somebody takes it over in ten seconds.
            log.warning("Conversation %s failed: %r", content[b"conversation"].decode(), error)

    async def _answer(self, content: dict[bytes, bytes], still_mine: StillMine) -> None:
        conversation, message = int(content[b"conversation"]), int(content[b"message"])
        run = partial(self._run, still_mine=still_mine)
        # If a worker has died while it answered an earlier message, that comes first. Perhaps its answer covers this one, too.
        begun = int(await self.redis.hget(BEGUN, str(conversation)) or 0)
        if begun and begun != message:
            await run(conversation, begun)
        saved = await run(conversation, message)
        if not saved.values:
            covered = {int(number) for number in await cast(Awaitable[set[bytes]], self.redis.smembers(f"{COVERED}:{conversation}"))}
            if message in covered:
                return
            await self.redis.hset(BEGUN, str(conversation), str(message))
            saved = await run(conversation, message, {"conversation": conversation, "message": message, "covered": sorted(covered)})
        if b"farah" in content and _waits_for_farah(saved):
            await run(conversation, message, Command(resume=content[b"farah"].decode()))

    async def _run(self, conversation: int, message: int, start: Any = None, *, still_mine: StillMine) -> StateSnapshot:
        """Starts the run that answers this message, or goes on with it, if a worker has died in the middle of it."""
        thread: RunnableConfig = {"configurable": {"thread_id": f"{conversation}/{message}"}}
        saved = await self.graph.aget_state(thread)
        # Don't ask for `saved.next` here. A step that is done is missing there, even if nobody has noted yet which one comes after it.
        if start or (saved.tasks and not _waits_for_farah(saved)):
            await self.graph.ainvoke(start, thread, durability="sync", context={"still_mine": still_mine})
            saved = await self.graph.aget_state(thread)
        if covers := saved.values.get("covers"):
            await self.redis.sadd(f"{COVERED}:{conversation}", *map(str, covers))
            await self.redis.expire(f"{COVERED}:{conversation}", TWO_DAYS)
        return saved

    @contextlib.asynccontextmanager
    async def _alone_with(self, job: bytes, conversation: int) -> AsyncIterator[StillMine]:
        """Only one worker at a time talks to a guest. It keeps the job and the conversation for as long as it gives signs of life."""
        lock: Lock = self.redis.lock(f"desk:talks:{conversation}", timeout=self.silent_for, sleep=0.2)
        me = asyncio.current_task()
        assert me

        async def give_signs_of_life() -> None:
            while True:
                await self.redis.xclaim(JOBS, WORKERS, self.name, 0, [job], justid=True)
                with contextlib.suppress(LockError):
                    await lock.reacquire()
                await asyncio.sleep(self.alive_every)

        pulse = asyncio.create_task(give_signs_of_life())
        try:
            await lock.acquire()
            yield lock.owned
        finally:
            pulse.cancel()
            with contextlib.suppress(LockError):
                await lock.release()


async def main() -> None:
    from nightdesk.settings import a_desk

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    async with a_desk() as (redis, graph, errands):
        log.info("A worker is ready.")
        await Worker(redis, graph, errands).run()


if __name__ == "__main__":
    asyncio.run(main())
