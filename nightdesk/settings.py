"""Puts the desk together for a server. Everything that differs from place to place comes from the environment."""

import asyncio
import contextlib
import os
from collections.abc import AsyncIterator
from typing import Any, ClassVar

import httpx
from langgraph.graph.state import CompiledStateGraph
from redis.asyncio import Redis

from nightdesk import model, vectors
from nightdesk.book import WORLD, Book, InMemory, street, town
from nightdesk.desk import Desk
from nightdesk.errands import Doors, Errands, N8n
from nightdesk.hostaway import ADDRESS, Hostaway
from nightdesk.memory import RedisMemory

RECORDINGS = WORLD.parent / "recordings"


class SharedToken:
    """All workers use one token for Hostaway, as Hostaway asks for."""

    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def get(self) -> str | None:
        token: Any = await self.redis.get("desk:token")
        return token.decode() if token else None

    async def set(self, token: str) -> None:
        await self.redis.set("desk:token", token)


class SharedTurns:
    """Airtable takes five requests a second from all workers together, so they take turns with their errands.

    After the sixth request it closes for half a minute. If everybody who has waited came back at the same moment, it would close again.
    """

    # In n8n, a call makes three requests at once and one more when it is answered. A line on the list makes one.
    SECONDS: ClassVar = {"wake": 2, "morning-list": 0.5}

    def __init__(self, redis: Redis, second: float = 1) -> None:
        self.redis, self.second = redis, second

    async def wait(self, errand: str) -> None:
        lasts = int(self.SECONDS[errand] * self.second * 1000)
        while not await self.redis.set("desk:turn", errand, px=lasts, nx=True):
            # A call asks far more often. So it doesn't wait behind the whole list.
            await asyncio.sleep(self.second * (0.02 if errand == "wake" else 0.2))


def redis() -> Redis:
    return Redis.from_url(os.environ["REDIS_URL"])


def the_model() -> model.Model:
    """The real one, or what it has answered before."""
    if os.environ.get("MODEL", "recorded") == "live":
        return model.Live(os.environ["MODEL_URL"])
    answers: dict[str, dict[str, Any]] = {}
    for file in sorted(RECORDINGS.glob("desk*.jsonl")):
        answers |= model.load(file)
    return model.Recorded(answers, float(os.environ.get("MODEL_PACE", "0")))


async def the_book(small: vectors.Vectors) -> Book:
    """The notes in Milvus. Without an address for it, they stay in this process, which is plenty for one street."""
    if uri := os.environ.get("MILVUS_URI"):
        from nightdesk.milvus import Milvus

        return Milvus(uri)
    notes = [*town(), *(note for branch in range(int(os.environ.get("STREETS", "1"))) for note in street(branch))]
    lines = sorted({note.line for note in notes})
    return InMemory(notes, dict(zip(lines, await small.of(lines), strict=True)))


@contextlib.asynccontextmanager
async def a_desk() -> AsyncIterator[tuple[Redis, CompiledStateGraph[Any, Any, Any, Any], Errands]]:
    memory = redis()
    async with (
        httpx.AsyncClient(base_url=os.environ.get("HOSTAWAY_URL", ADDRESS), timeout=20) as hostaway,
        httpx.AsyncClient(base_url=os.environ["LOCKS_URL"], timeout=20) as locks,
        httpx.AsyncClient(base_url=os.environ["ERRANDS_URL"], timeout=20, headers={"X-Desk-Key": os.environ["DESK_KEY"]}) as n8n,
    ):
        errands = N8n(n8n, SharedTurns(memory).wait)
        small = vectors.Recorded(RECORDINGS / "vectors.jsonl", vectors.live() if os.environ.get("VECTORS") == "live" else None)
        desk = Desk(
            Hostaway(hostaway, os.environ["HOSTAWAY_CLIENT_ID"], os.environ["HOSTAWAY_CLIENT_SECRET"], SharedToken(memory)),
            Doors(locks),
            errands,
            await the_book(small),
            small,
            the_model(),
        )
        yield memory, desk.graph(RedisMemory(memory)), errands
    await memory.aclose()
