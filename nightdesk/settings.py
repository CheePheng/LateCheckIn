"""Puts the desk together for a server. Everything that differs from place to place comes from the environment."""

import contextlib
import os
from collections.abc import AsyncIterator
from typing import Any

import httpx
from langgraph.graph.state import CompiledStateGraph
from redis.asyncio import Redis

from nightdesk import model, vectors
from nightdesk.book import WORLD
from nightdesk.desk import Desk
from nightdesk.errands import Doors, Errands, N8n
from nightdesk.hostaway import ADDRESS, Hostaway
from nightdesk.memory import RedisMemory
from nightdesk.milvus import Milvus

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


def redis() -> Redis:
    return Redis.from_url(os.environ["REDIS_URL"])


def the_model() -> model.Model:
    """The real one, or what it has answered before."""
    if os.environ.get("MODEL", "recorded") == "live":
        return model.Live(os.environ["MODEL_URL"])
    answers: dict[str, dict[str, Any]] = {}
    for file in sorted(RECORDINGS.glob("desk*.jsonl")):
        answers |= model.load(file)
    return model.Recorded(answers)


@contextlib.asynccontextmanager
async def a_desk() -> AsyncIterator[tuple[Redis, CompiledStateGraph[Any, Any, Any, Any], Errands]]:
    memory = redis()
    async with (
        httpx.AsyncClient(base_url=os.environ.get("HOSTAWAY_URL", ADDRESS), timeout=20) as hostaway,
        httpx.AsyncClient(base_url=os.environ["LOCKS_URL"], timeout=20) as locks,
        httpx.AsyncClient(base_url=os.environ["ERRANDS_URL"], timeout=20, headers={"X-Desk-Key": os.environ["DESK_KEY"]}) as n8n,
    ):
        errands = N8n(n8n)
        desk = Desk(
            Hostaway(hostaway, os.environ["HOSTAWAY_CLIENT_ID"], os.environ["HOSTAWAY_CLIENT_SECRET"], SharedToken(memory)),
            Doors(locks),
            errands,
            Milvus(os.environ["MILVUS_URI"]),
            vectors.Recorded(RECORDINGS / "vectors.jsonl", vectors.live() if os.environ.get("VECTORS") == "live" else None),
            the_model(),
        )
        yield memory, desk.graph(RedisMemory(memory)), errands
    await memory.aclose()
