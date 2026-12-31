"""Talks to Hostaway: reads bookings and messages, and sends the answers. It keeps to the limits that Hostaway sets."""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from datetime import date
from typing import Any, Protocol

import httpx

ADDRESS = "https://api.hostaway.com"


class Tokens(Protocol):
    """Where the sign-in token is kept, so that all workers share one. Hostaway asks for that."""

    async def get(self) -> str | None: ...
    async def set(self, token: str) -> None: ...


class InMemoryToken:
    def __init__(self) -> None:
        self.token: str | None = None

    async def get(self) -> str | None:
        return self.token

    async def set(self, token: str) -> None:
        self.token = token


class Hostaway:
    def __init__(
        self,
        http: httpx.AsyncClient,
        client_id: str,
        client_secret: str,
        tokens: Tokens | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.http, self.client_id, self.client_secret = http, client_id, client_secret
        self.tokens = tokens or InMemoryToken()
        self.sleep = sleep

    async def conversation(self, number: int) -> dict[str, Any]:
        return dict(await self._call("GET", f"/v1/conversations/{number}"))

    async def messages(self, conversation: int) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = await self._call("GET", f"/v1/conversations/{conversation}/messages", params={"limit": 100})
        return sorted(found, key=lambda message: message["id"])

    async def listing(self, number: int) -> dict[str, Any]:
        return dict(await self._call("GET", f"/v1/listings/{number}"))

    async def reservation(self, number: int) -> dict[str, Any]:
        return dict(await self._call("GET", f"/v1/reservations/{number}"))

    async def reservations(self, listing: int) -> list[dict[str, Any]]:
        return list(await self._call("GET", "/v1/reservations", params={"listingId": listing, "limit": 100}))

    async def calendar(self, listing: int, first: date, last: date) -> list[dict[str, Any]]:
        days = {"startDate": first.isoformat(), "endDate": last.isoformat(), "includeResources": 1}
        return list(await self._call("GET", f"/v1/listings/{listing}/calendar", params=days))

    async def send(self, conversation: int, text: str, kind: str) -> bool:
        """Sends a message once. False means that Hostaway has failed. It can have gone out all the same, so somebody has to look."""
        content = {"body": text, "communicationType": kind}
        try:
            await self._call("POST", f"/v1/conversations/{conversation}/messages", json=content)
        except httpx.TransportError:
            return False
        except httpx.HTTPStatusError as error:
            if error.response.status_code < 500:
                raise
            return False
        return True

    async def _call(self, method: str, path: str, **more: Any) -> Any:
        refused = failed = 0
        while True:
            token = await self.tokens.get() or await self._sign_in()
            answer = await self.http.request(method, path, headers={"Authorization": f"Bearer {token}"}, **more)
            if answer.status_code == 429:
                # The header is a moment, not a pause. Whoever is refused again waits twice as long, plus a bit of chance.
                refused += 1
                pause = max(0.0, float(answer.headers.get("X-RateLimit-Retry-After", time.time() + 5)) - time.time())
                await self.sleep(min(pause * 2 ** (refused - 1), 120) + random.random())
            elif answer.status_code == 403 and failed < 2:
                failed += 1
                await self._sign_in()
            elif answer.status_code >= 500 and method == "GET" and failed < 4:
                failed += 1
                await self.sleep(2**failed * 0.25)
            else:
                return answer.raise_for_status().json()["result"]

    async def _sign_in(self) -> str:
        form = {"grant_type": "client_credentials", "client_id": self.client_id, "client_secret": self.client_secret, "scope": "general"}
        answer = await self.http.post("/v1/accessTokens", data=form)
        token = str(answer.raise_for_status().json()["access_token"])
        await self.tokens.set(token)
        return token
