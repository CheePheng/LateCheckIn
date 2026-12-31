"""What has to happen outside of the conversation. n8n does it: it writes the morning list into Airtable, and it rings Farah."""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

import httpx


class Errands(Protocol):
    async def write_down(self, line: dict[str, Any]) -> None:
        """Puts one line on the morning list. The same key never makes a second line."""

    async def wake(self, call: dict[str, Any]) -> None:
        """Rings whoever is on duty, and comes back only when a phone rings. The answer reaches the desk later."""


# What n8n says when an errand is done. "200" proves nothing: it says that, too, when a workflow ends early, and while it is starting.
DONE = {"morning-list": "written_down", "wake": "ringing"}


class N8n:
    def __init__(
        self, http: httpx.AsyncClient, my_turn: Callable[[str], Awaitable[None]], sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    ) -> None:
        self.http, self.my_turn, self.sleep = http, my_turn, sleep

    async def write_down(self, line: dict[str, Any]) -> None:
        await self._call("morning-list", line)

    async def wake(self, call: dict[str, Any]) -> None:
        await self._call("wake", call)

    async def _call(self, errand: str, content: dict[str, Any]) -> None:
        """Tries again for about a minute, because Airtable closes for thirty seconds after too many requests."""
        for pause in (1, 2, 4, 8, 16, 32, 0):
            await self.my_turn(errand)
            with contextlib.suppress(httpx.TransportError):
                answer = await self.http.post(errand, json=content)
                if answer.is_success and DONE[errand] in answer.text:
                    return
            await self.sleep(pause)
        raise ConnectionError(f"n8n didn't do it: {errand}")


class Doors:
    """The cloud of the door locks."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    async def lock(self, listing: int) -> dict[str, Any]:
        return dict((await self.http.get(f"/locks/{listing}")).raise_for_status().json())
