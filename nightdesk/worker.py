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
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from redis.asyncio import Redis
from redis.asyncio.lock import Lock
from redis.exceptions import LockError, ResponseError

from nightdesk.errands import Errands

JOBS, WORKERS, ANSWERED, FAILED, TAKEN_OVER = "desk:jobs", "workers", "desk:answered", "desk:failed", "desk:taken-over"
Job = tuple[bytes, dict[bytes, bytes]]
log = logging.getLogger("nightdesk")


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
            return left[0]  # type: ignore[no-any-return]
        new: Any = await self.redis.xreadgroup(WORKERS, self.name, {JOBS: ">"}, count=1, block=int(self.silent_for * 50))
        return new[0][1][0] if new else None

    async def do(self, job: Job) -> None:
        number, content = job
        try:
            async with self._alone_with(number, int(content[b"conversation"])) as still_mine:
                await self._answer(content, still_mine)
            await self.redis.xack(JOBS, WORKERS, number)
            await self.redis.xdel(JOBS, number)
        except Exception as error:
            # The job stays on the list, and somebody tries again in ten seconds. After a minute of that a person has to know.
            log.warning("Conversation %s failed: %r", content[b"conversation"].decode(), error)
            if await self.redis.hincrby(FAILED, number.decode(), 1) == 6:
                key = f"{content[b'conversation'].decode()}-{content[b'message'].decode()}-stuck"
                await self.errands.wake(
                    {"key": key, "home": "", "why": "The desk can't answer a guest. Please look into Hostaway.", "at": ""}
                )

    async def _answer(self, content: dict[bytes, bytes], still_mine: Callable[[], Awaitable[bool]]) -> None:
        conversation, message = int(content[b"conversation"]), int(content[b"message"])
        thread: RunnableConfig = {"configurable": {"thread_id": f"{conversation}/{message}"}}
        before = await self.graph.aget_state(thread)
        waits_for_farah = any(task.interrupts for task in before.tasks)
        go_on: dict[str, Any] = {"config": thread, "durability": "sync", "context": {"still_mine": still_mine}}
        if b"farah" in content:
            if before.next:
                await self.graph.ainvoke(Command(resume=content[b"farah"].decode()) if waits_for_farah else None, **go_on)
            return
        start: Any = None
        if not before.values:
            since = int(await self.redis.hget(ANSWERED, str(conversation)) or 0)
            if since >= message:
                return  # Hostaway has told us twice, or an earlier answer has covered this message, too.
            start = {"conversation": conversation, "message": message, "since": since}
        elif waits_for_farah or not before.next:
            return  # A dead worker had finished it, and just couldn't say so any more.
        after = await self.graph.ainvoke(start, **go_on)
        await self.redis.hset(ANSWERED, str(conversation), str(after["newest"]))

    @contextlib.asynccontextmanager
    async def _alone_with(self, job: bytes, conversation: int) -> AsyncIterator[Callable[[], Awaitable[bool]]]:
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
