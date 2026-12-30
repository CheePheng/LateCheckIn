"""Two invented services: the cloud of the door locks, and a telephone that rings and waits for an answer."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from standins.world import Locks


@dataclass
class Phone:
    """Rings, and gives the answer back to whoever rang. In a test somebody picks up by themselves after a while."""

    answer: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None
    picks_up_after: float | None = None
    says: str = "I'm on my way. I'll be with you in 10 minutes."
    calls: list[dict[str, Any]] = field(default_factory=list)
    waiting: set[asyncio.Task[None]] = field(default_factory=set)

    def ring(self, call: dict[str, Any]) -> dict[str, Any]:
        call = {"id": len(self.calls) + 1, "status": "ringing"} | call
        self.calls.append(call)
        if self.picks_up_after is not None:
            task = asyncio.create_task(self._pick_up(call))
            self.waiting.add(task)
            task.add_done_callback(self.waiting.discard)
        return call

    async def _pick_up(self, call: dict[str, Any]) -> None:
        await asyncio.sleep(self.picks_up_after or 0)
        await self.pick_up(call["id"], self.says)

    async def pick_up(self, number: int, text: str) -> None:
        call = self.calls[number - 1]
        call |= {"status": "answered", "answer": text}
        if self.answer:
            await self.answer(call["answer_to"], {"answer": text})


def app(locks: Locks, phone: Phone) -> FastAPI:
    api = FastAPI(title="Stand-in for the door locks and the telephone")

    @api.get("/locks/{listing}")
    async def one_lock(listing: int) -> JSONResponse:
        try:
            return JSONResponse(asdict(locks.get(listing)))
        except KeyError:
            return JSONResponse({"error": "no lock at this home"}, 404)

    @api.post("/calls")
    async def ring(request: Request) -> JSONResponse:
        return JSONResponse(phone.ring(await request.json()), 201)

    @api.put("/_standin/locks/{listing}")
    async def change_lock(listing: int, request: Request) -> JSONResponse:
        locks.set(listing, await request.json())
        return JSONResponse(asdict(locks.get(listing)))

    @api.get("/_standin/calls")
    async def calls() -> JSONResponse:
        return JSONResponse(phone.calls)

    @api.post("/_standin/calls/{number}/answer")
    async def answer(number: int, request: Request) -> JSONResponse:
        await phone.pick_up(number, (await request.json())["answer"])
        return JSONResponse(phone.calls[number - 1])

    return api
