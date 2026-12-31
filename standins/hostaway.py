"""Stands in for Hostaway's API v1: the part of it that the night desk uses."""

import asyncio
import hashlib
import math
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs

import httpx
from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from standins.limits import Window
from standins.world import BOOKINGS, HOMES, home_of, in_utc, listing_id, moment

ACCOUNT = 10450
TOO_MANY = (
    "This error occurs because a server detects that your application has exceeded the rate limits or has made too many requests in a given"
    " period of time."
)
Send = Callable[[dict[str, Any]], Awaitable[int]]


@dataclass
class Settings:
    client_id: str = str(ACCOUNT)
    client_secret: str = "standin-secret"
    messages_a_minute: int = 30
    requests_in_ten_seconds: int = 200
    # Hostaway tries again three times: "about a minute later", and then with growing pauses.
    pauses: tuple[float, ...] = (60, 240, 960)
    # "There are the cases when you can receive more than one notification about the same update."
    every_nth_twice: int = 5
    # No documentation says so, but it happens everywhere: an error comes back, and every second time the message has gone out all the same.
    every_nth_send_fails: int = 0


@dataclass
class Hostaway:
    settings: Settings = field(default_factory=Settings)
    webhook: Send | None = None
    conversations: dict[int, dict[str, Any]] = field(default_factory=dict)
    messages: list[dict[str, Any]] = field(default_factory=list)
    log: list[dict[str, Any]] = field(default_factory=list)
    tokens: set[str] = field(default_factory=set)
    deliveries: set[asyncio.Task[None]] = field(default_factory=set)
    sends: int = 0
    failed_sends: int = 0

    def __post_init__(self) -> None:
        self.sending = Window(self.settings.messages_a_minute, 60)
        self.everything_else = Window(self.settings.requests_in_ten_seconds, 10)

    # What the documentation calls the objects

    def reservation(self, booking: dict[str, Any], branch: int) -> dict[str, Any]:
        first, _, last = booking["guest"].partition(" ")
        return {
            "id": booking["id"] + 10000 * branch,
            "listingMapId": listing_id(booking["home"], branch),
            "channelId": 2000,
            "channelName": "direct",
            "guestName": booking["guest"],
            "guestFirstName": first,
            "guestLastName": last,
            "guestEmail": booking["email"],
            "phone": booking["phone"],
            "numberOfGuests": booking["guests"],
            "arrivalDate": booking["arrives"].isoformat(),
            "departureDate": booking["leaves"].isoformat(),
            "checkInTime": int(HOMES["check_in"][:2]),
            "checkOutTime": int(HOMES["check_out"][:2]),
            "nights": (booking["leaves"] - booking["arrives"]).days,
            "isPaid": int(booking["open"] == 0),
            "remainingBalance": booking["open"],
            "currency": "MYR",
            "status": "cancelled" if booking.get("cancelled") else "new",
            "doorCode": booking.get("code"),
            "guestLocale": booking["language"],
        }

    def reservations(self, listing: int | None = None, branch: int = 0) -> list[dict[str, Any]]:
        home = None
        if listing is not None:
            home, branch = home_of(listing)
        return [self.reservation(b, branch) for b in BOOKINGS if home in (None, b["home"])]

    def calendar(self, listing: int, start: date, end: date, with_reservations: bool) -> list[dict[str, Any]]:
        booked = [r for r in self.reservations(listing) if r["status"] != "cancelled"]
        days = []
        for n in range((end - start).days + 1):
            day = (start + timedelta(days=n)).isoformat()
            here = [r for r in booked if r["arrivalDate"] <= day < r["departureDate"]]
            days.append(
                {
                    "id": listing * 1000 + n,
                    "date": day,
                    "isAvailable": int(not here),
                    "status": "reserved" if here else "available",
                    "reservations": here if with_reservations else [],
                }
            )
        return days

    def open_conversation(self, listing: int, booking: int | None, address: str) -> dict[str, Any]:
        number = 1400 + len(self.conversations) + 1
        self.conversations[number] = {
            "id": number,
            "accountId": ACCOUNT,
            "listingMapId": listing,
            "reservationId": booking,
            "type": "host-guest-email" if "@" in address else "host-guest-sms",
            "recipientEmail": address if "@" in address else None,
            "phone": None if "@" in address else address,
            "hasUnreadMessages": 0,
        }
        return self.conversations[number]

    def add_message(self, conversation: int, body: str, incoming: bool, at: datetime) -> dict[str, Any]:
        thread = self.conversations[conversation]
        message = {
            "id": 90000 + len(self.messages) + 1,
            "accountId": ACCOUNT,
            "listingMapId": thread["listingMapId"],
            "reservationId": thread["reservationId"],
            "conversationId": conversation,
            "body": body,
            "communicationType": "email" if thread["recipientEmail"] else "sms",
            "status": "sent",
            "isIncoming": int(incoming),
            "isSeen": 0,
            "sentUsingHostaway": int(not incoming),
            "hash": hashlib.md5(f"{conversation}{len(self.messages)}{body}".encode(), usedforsecurity=False).hexdigest(),
            "listingTimeZoneName": "Asia/Kuala_Lumpur",
            "date": in_utc(at),
            "attachments": [],
        }
        self.messages.append(message)
        thread["hasUnreadMessages"] = int(incoming)
        return message

    # The webhook

    def announce(self, message: dict[str, Any]) -> None:
        """Tells the desk about a new message, as the documentation of the unified webhooks describes it."""
        event = {
            "object": "conversationMessage",
            "event": "message.received",
            "accountId": ACCOUNT,
            "listingMapId": message["listingMapId"],
            "objectId": message["id"],
            "data": message,
        }
        times = 2 if self.settings.every_nth_twice and message["id"] % self.settings.every_nth_twice == 0 else 1
        for _ in range(times):
            task = asyncio.create_task(self._deliver(event))
            self.deliveries.add(task)
            task.add_done_callback(self.deliveries.discard)

    async def _deliver(self, event: dict[str, Any]) -> None:
        if self.webhook is None:
            return
        for pause in (0, *self.settings.pauses):
            await asyncio.sleep(pause)
            try:
                status = await self.webhook(event)
            except httpx.HTTPError:
                status = 0
            self.log.append({"object": event["object"], "objectId": event["objectId"], "event": event["event"], "responseStatus": status})
            # No connection, 429 and 5xx are tried again. Every other error is final.
            if status and status != 429 and status < 500:
                return


def app(hostaway: Hostaway) -> FastAPI:
    api = FastAPI(title="Stand-in for Hostaway")
    v1, standin = APIRouter(prefix="/v1"), APIRouter(prefix="/_standin/hostaway")

    def ok(result: Any, status: int = 200) -> JSONResponse:
        many = {"limit": None, "offset": None, "count": len(result)} if isinstance(result, list) else {}
        return JSONResponse({"status": "success", "result": result} | many, status)

    def fail(status: int, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
        return JSONResponse({"status": "fail", "message": message}, status, headers)

    @api.middleware("http")
    async def limits_and_token(request: Request, call_next: Callable[[Request], Awaitable[Any]]) -> Any:
        if not request.url.path.startswith("/v1/"):
            return await call_next(request)
        sending = request.method == "POST" and request.url.path.endswith("/messages")
        window = hostaway.sending if sending else hostaway.everything_else
        room, left, again = window.take("account")
        headers = {"X-RateLimit-Limit": str(window.allowed), "X-RateLimit-Remaining": str(left)}
        if not room:
            # This header is a moment (Unix time in seconds), not a pause.
            headers |= {"X-RateLimit-Retry-After": str(math.ceil(again)), "X-RateLimit-Applied": "endpoint" if sending else "account"}
            return fail(429, TOO_MANY, headers)
        if request.url.path != "/v1/accessTokens" and request.headers.get("authorization", "")[7:] not in hostaway.tokens:
            return fail(403, "Access denied.")
        response = await call_next(request)
        response.headers.update(headers)
        return response

    @v1.post("/accessTokens")
    async def sign_in(request: Request) -> JSONResponse:
        form = {name: values[0] for name, values in parse_qs((await request.body()).decode()).items()}
        wanted = {"grant_type": "client_credentials", "scope": "general"}
        wanted |= {"client_id": hostaway.settings.client_id, "client_secret": hostaway.settings.client_secret}
        if form != wanted:
            return JSONResponse({"error": "invalid_client", "message": "Client authentication failed"}, 401)
        hostaway.tokens.add(token := secrets.token_hex(16))
        return JSONResponse({"token_type": "Bearer", "expires_in": 15897600, "access_token": token})

    @v1.get("/listings/{listing}")
    async def one_listing(listing: int) -> JSONResponse:
        try:
            number, _ = home_of(listing)
        except KeyError:
            return fail(404, "Listing not found")
        home = HOMES["homes"][number - 1]
        address = f"{number} Kelp Lane, {HOMES['town']}"
        return ok(
            {"id": listing, "name": home["name"], "address": address, "personCapacity": home["sleeps"], "timeZoneName": "Asia/Kuala_Lumpur"}
        )

    @v1.get("/listings/{listing}/calendar")
    async def calendar(listing: int, startDate: date, endDate: date, includeResources: int = 0) -> JSONResponse:
        return ok(hostaway.calendar(listing, startDate, endDate, bool(includeResources)))

    @v1.get("/reservations")
    async def reservations(listingId: int | None = None, limit: int = 100, offset: int = 0) -> JSONResponse:
        return ok(hostaway.reservations(listingId)[offset : offset + limit])

    @v1.get("/reservations/{number}")
    async def one_reservation(number: int) -> JSONResponse:
        branch, booking = divmod(number, 10000)
        found = [r for r in hostaway.reservations(branch=branch) if r["id"] == number]
        return ok(found[0]) if found and booking else fail(404, "Reservation not found")

    @v1.get("/conversations/{number}")
    async def one_conversation(number: int) -> JSONResponse:
        thread = hostaway.conversations.get(number)
        return ok(thread) if thread else fail(404, "Conversation not found")

    @v1.get("/conversations/{number}/messages")
    async def read_messages(number: int, limit: int = 100, offset: int = 0) -> JSONResponse:
        if number not in hostaway.conversations:
            return fail(404, "Conversation not found")
        return ok([m for m in hostaway.messages if m["conversationId"] == number][offset : offset + limit])

    @v1.post("/conversations/{number}/messages")
    async def send_message(number: int, request: Request) -> JSONResponse:
        content = await request.json()
        if number not in hostaway.conversations:
            return fail(404, "Conversation not found")
        if not str(content.get("body", "")).strip():
            return fail(400, "body is required")
        hostaway.sends += 1
        every = hostaway.settings.every_nth_send_fails
        fails = bool(every) and hostaway.sends % every == 0
        hostaway.failed_sends += fails
        if fails and hostaway.failed_sends % 2:
            return fail(502, "Bad Gateway")
        last = max(m["date"] for m in hostaway.messages if m["conversationId"] == number)
        sent = hostaway.add_message(number, content["body"], False, datetime.fromisoformat(last + "+00:00") + timedelta(seconds=20))
        return fail(502, "Bad Gateway") if fails else ok(sent)

    @standin.post("/conversations")
    async def start(request: Request) -> JSONResponse:
        """A guest's side of a conversation: who writes about which home, and what was written before."""
        c = await request.json()
        listing = listing_id(c["home"], c.get("branch", 0))
        booking = next((b for b in BOOKINGS if b["id"] == c["from"]), None)
        address = c.get("address") or (booking["phone"] if booking else "+60 00-555 0199")
        thread = hostaway.open_conversation(listing, booking["id"] + 10000 * c.get("branch", 0) if booking else None, address)
        lines = c.get("earlier", [])
        for n, line in enumerate(lines):
            before = moment(c["at"]) - timedelta(minutes=4 * (len(lines) - n))
            hostaway.add_message(thread["id"], line.get("guest") or line["desk"], "guest" in line, before)
        return ok(thread)

    @standin.post("/conversations/{number}/guest")
    async def guest_writes(number: int, request: Request) -> JSONResponse:
        c = await request.json()
        message = hostaway.add_message(number, c["text"], True, moment(c["at"]))
        hostaway.announce(message)
        return ok(message)

    @standin.get("/messages")
    async def all_messages() -> JSONResponse:
        return ok(hostaway.messages)

    @standin.get("/failed-sends")
    async def failed_sends() -> JSONResponse:
        return ok(hostaway.failed_sends)

    @standin.get("/webhook-log")
    async def webhook_log() -> JSONResponse:
        return ok(hostaway.log)

    api.include_router(v1)
    api.include_router(standin)
    return api
