"""The whole desk in one process, with the stand-ins beside it. The tests, the exam and the page in the browser use it.

The desk itself is the same one as on the server. Only its surroundings are smaller: no Redis, no Milvus and no n8n.
"""

from collections.abc import AsyncIterator
from typing import Any

import httpx
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from nightdesk.book import InMemory, street, town
from nightdesk.desk import Desk, State
from nightdesk.errands import Doors
from nightdesk.hostaway import ADDRESS, Hostaway
from nightdesk.model import Model
from nightdesk.vectors import Vectors
from standins import doors_and_phone, hostaway
from standins.world import BOOKINGS, Locks, listing_id, moment

STRANGERS_PHONE = "+60 00-555 0199"
NOTES = [*street(), *town()]


class Notebook:
    """The errands without n8n: what would be on Farah's list, and who would have been rung."""

    def __init__(self) -> None:
        self.morning: dict[str, dict[str, Any]] = {}
        self.calls: dict[str, dict[str, Any]] = {}

    async def write_down(self, line: dict[str, Any]) -> None:
        self.morning[line["key"]] = line

    async def wake(self, call: dict[str, Any]) -> None:
        self.calls[call["key"]] = call


class Pocket:
    def __init__(self, model: Model, vectors: Vectors, memory: BaseCheckpointSaver[Any] | None = None) -> None:
        self.hostaway = hostaway.Hostaway(hostaway.Settings(messages_a_minute=1000, requests_in_ten_seconds=100000))
        self.locks, self.notebook, self.model, self.vectors = Locks(), Notebook(), model, vectors
        self.memory = memory or InMemorySaver()

    async def __aenter__(self) -> Pocket:
        """Opens the desk. It talks to the stand-ins over HTTP, like on the server, but the calls never leave this process."""
        there = httpx.ASGITransport(app=hostaway.app(self.hostaway))
        doors = httpx.ASGITransport(app=doors_and_phone.app(self.locks, doors_and_phone.Phone()))
        self.https = [httpx.AsyncClient(transport=there, base_url=ADDRESS), httpx.AsyncClient(transport=doors, base_url="http://locks")]
        settings = self.hostaway.settings
        lines = {note.line for note in NOTES}
        vectors = dict(zip(sorted(lines), await self.vectors.of(sorted(lines)), strict=True))
        desk = Desk(
            Hostaway(self.https[0], settings.client_id, settings.client_secret),
            Doors(self.https[1]),
            self.notebook,
            InMemory(NOTES, vectors),
            self.vectors,
            self.model,
        )
        self.graph = desk.graph(self.memory)
        return self

    async def __aexit__(self, *_: object) -> None:
        for http in self.https:
            await http.aclose()

    def begin(self, scene: dict[str, Any]) -> int:
        """Sets the stage for a conversation: which home, whose phone, the state of the lock, and what was written before."""
        booking = next((b for b in BOOKINGS if b["id"] == scene["from"]), None)
        address = booking["phone"] if booking else STRANGERS_PHONE
        number = self.hostaway.open_conversation(listing_id(scene["home"]), booking["id"] if booking else None, address)["id"]
        if lock := scene.get("lock"):
            self.locks.set(listing_id(scene["home"]), lock)
        for line in scene.get("earlier", []):
            self.hostaway.add_message(number, line.get("guest") or line["desk"], "guest" in line, moment(scene["at"]))
        return int(number)

    def guest_writes(self, conversation: int, text: str, at: str) -> int:
        return int(self.hostaway.add_message(conversation, text, True, moment(at))["id"])

    async def answer(self, conversation: int, message: int) -> AsyncIterator[dict[str, Any]]:
        """Lets the desk answer, and hands out every line of its log as soon as it is written."""
        start: State = {"conversation": conversation, "message": message}
        async for line in self._run(start, conversation, message):
            yield line

    async def go_on(self, conversation: int, message: int) -> AsyncIterator[dict[str, Any]]:
        """Another computer takes over: it knows nothing but what was saved."""
        async for line in self._run(None, conversation, message):
            yield line

    async def farah_says(self, conversation: int, message: int, text: str) -> AsyncIterator[dict[str, Any]]:
        async for line in self._run(Command(resume=text), conversation, message):
            yield line

    async def _run(self, start: State | Command[Any] | None, conversation: int, message: int) -> AsyncIterator[dict[str, Any]]:
        async for update in self.graph.astream(start, self.thread(conversation, message), stream_mode="updates", durability="sync"):
            for changes in update.values():
                for line in changes.get("log", []) if isinstance(changes, dict) else []:
                    yield line

    @staticmethod
    def thread(conversation: int, message: int) -> RunnableConfig:
        return {"configurable": {"thread_id": f"{conversation}/{message}"}}

    def replies(self, conversation: int, after: int) -> list[str]:
        """What the desk has sent since this message."""
        return [
            m["body"] for m in self.hostaway.messages if m["conversationId"] == conversation and not m["isIncoming"] and m["id"] > after
        ]
