"""The desk's own address. n8n calls it when a guest has written, and when Farah has answered. It notes the job and says yes at once."""

import hmac
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from nightdesk.memory import RedisMemory
from nightdesk.settings import redis
from nightdesk.worker import JOBS, TAKEN_OVER


class GuestWrote(BaseModel):
    conversation: int
    message: int
    event: str = ""


class FarahAnswered(BaseModel):
    key: str
    answer: str
    who: str = ""


@asynccontextmanager
async def _connected(app: FastAPI) -> AsyncIterator[None]:
    app.state.redis = redis()
    yield
    await app.state.redis.aclose()


async def from_n8n(x_desk_key: Annotated[str, Header()] = "") -> None:
    if not hmac.compare_digest(x_desk_key.encode(), os.environ["DESK_KEY"].encode()):
        raise HTTPException(403, "Wrong key")


app = FastAPI(title="The night desk", lifespan=_connected)


@app.post("/messages", status_code=202, dependencies=[Depends(from_n8n)])
async def a_guest_wrote(it: GuestWrote, request: Request) -> dict[str, bool]:
    await request.app.state.redis.xadd(JOBS, {"conversation": it.conversation, "message": it.message})
    return {"noted": True}


@app.post("/answers", status_code=202, dependencies=[Depends(from_n8n)])
async def farah_answered(it: FarahAnswered, request: Request) -> dict[str, bool]:
    conversation, message, *more = it.key.split("-")
    if not more:
        await request.app.state.redis.xadd(JOBS, {"conversation": conversation, "message": message, "farah": it.answer})
    return {"noted": True}


@app.get("/journal/{conversation}/{message}", dependencies=[Depends(from_n8n)])
async def journal(conversation: int, message: int, request: Request) -> list[dict[str, Any]]:
    """What the desk did about this message, step by step."""
    thread: RunnableConfig = {"configurable": {"thread_id": f"{conversation}/{message}"}}
    saved = await RedisMemory(request.app.state.redis).aget_tuple(thread)
    if not saved:
        raise HTTPException(404, "The desk doesn't know this message")
    lines: list[dict[str, Any]] = saved.checkpoint["channel_values"].get("log", [])
    return lines


@app.get("/health")
async def health(request: Request) -> dict[str, int]:
    """How many guests are waiting, and how often a worker had to finish what another one had begun."""
    redis = request.app.state.redis
    return {"waiting": await redis.xlen(JOBS), "taken_over": int(await redis.get(TAKEN_OVER) or 0)}
