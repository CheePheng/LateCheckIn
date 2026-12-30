"""What has to happen outside of the conversation. n8n does it: it writes the morning list into Airtable, and it rings Farah."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

import httpx


class Errands(Protocol):
    async def write_down(self, line: dict[str, Any]) -> None:
        """Puts one line on the morning list. The same key never makes a second line."""

    async def wake(self, call: dict[str, Any]) -> None:
        """Rings whoever is on duty. Their answer comes back to the desk later."""


class N8n:
    def __init__(self, http: httpx.AsyncClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None:
        self.http, self.sleep = http, sleep

    async def write_down(self, line: dict[str, Any]) -> None:
        await self._call("morning-list", line)

    async def wake(self, call: dict[str, Any]) -> None:
        await self._call("wake", call)

    async def _call(self, errand: str, content: dict[str, Any]) -> None:
        """Tries again for about a minute, because Airtable closes for thirty seconds after too many requests."""
        for pause in (1, 2, 4, 8, 16, 32, 0):
            try:
                answer = await self.http.post(errand, json=content)
                if answer.is_success or not pause:
                    answer.raise_for_status()
                    return
            except httpx.TransportError:
                if not pause:
                    raise
            await self.sleep(pause)


class Doors:
    """The cloud of the door locks."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    async def lock(self, listing: int) -> dict[str, Any]:
        return dict((await self.http.get(f"/locks/{listing}")).raise_for_status().json())
