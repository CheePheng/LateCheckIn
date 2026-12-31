"""All stand-ins in one program. The name in the address decides which one answers, as it does on the internet.

uvicorn standins.server:app --port 8000
"""

import asyncio
import contextlib
import os
from dataclasses import dataclass, field
from typing import Any

import httpx

from standins import airtable, doors_and_phone, hostaway
from standins.world import Locks


@dataclass
class Services:
    """Everything outside of the night desk, with one memory for each service."""

    hostaway: hostaway.Hostaway = field(default_factory=hostaway.Hostaway)
    airtable: airtable.Airtable = field(default_factory=airtable.Airtable)
    locks: Locks = field(default_factory=Locks)
    phone: doors_and_phone.Phone = field(default_factory=doors_and_phone.Phone)

    def __post_init__(self) -> None:
        self.apps = {
            "api.hostaway.com": hostaway.app(self.hostaway),
            "api.airtable.com": airtable.app(self.airtable),
            "phone": doors_and_phone.app(self.locks, self.phone),
        }

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "lifespan":
            while (await receive())["type"] != "lifespan.shutdown":
                await send({"type": "lifespan.startup.complete"})
            await send({"type": "lifespan.shutdown.complete"})
            return
        host = next((value.decode() for name, value in scope["headers"] if name == b"host"), "").split(":")[0]
        await self.apps.get(host, self.apps["phone"])(scope, receive, send)


def from_environment() -> Services:
    """The setup for a whole night on GitHub: Hostaway calls n8n, and Farah picks up without being asked."""
    address = os.environ.get("HOSTAWAY_WEBHOOK", "")
    login = (os.environ.get("HOSTAWAY_LOGIN", "hostaway"), os.environ.get("HOSTAWAY_PASSWORD", "standin-password"))
    outside = httpx.AsyncClient(timeout=20)

    async def call_webhook(event: dict[str, Any]) -> int:
        return (await outside.post(address, json=event, auth=login)).status_code

    async def give_back(where: str, content: dict[str, Any]) -> None:
        """Whoever picks up at once is quicker than n8n, which still notes the call and says "409". And sometimes n8n is starting again."""
        for pause in (1, 2, 4, 8, 16, 32, 32, 32, 0):
            with contextlib.suppress(httpx.TransportError):
                if (await outside.post(where, json=content)).is_success:
                    return
            await asyncio.sleep(pause)

    pauses = tuple(float(pause) for pause in os.environ.get("HOSTAWAY_PAUSES", "60,240,960").split(","))
    settings = hostaway.Settings(pauses=pauses, every_nth_send_fails=int(os.environ.get("HOSTAWAY_SEND_FAILS_EVERY", "0")))
    picks_up_after = os.environ.get("FARAH_PICKS_UP_AFTER")
    return Services(
        hostaway=hostaway.Hostaway(settings, call_webhook if address else None),
        phone=doors_and_phone.Phone(give_back, float(picks_up_after) if picks_up_after else None),
    )


app = from_environment()
