"""The opponent: a plain chatbot, the way most people would build it first. It has the same AI and gets everything at once.

One question holds the night rules, the whole house book, the town guide, the booking, the door lock and the calendar. The AI answers, and
says itself whether Farah has to be woken. It has no search, no code that decides, and no check.
"""

from datetime import timedelta
from typing import Any

import yaml

from nightdesk.book import WORLD
from nightdesk.forms import _form, prompt
from nightdesk.hostaway import Hostaway
from nightdesk.model import Model
from nightdesk.people import in_malaysia
from standins.world import HOMES, NIGHT, Locks, home_of

REPLY = _form(reply={"type": "string"}, wake={"type": "boolean"}, list={"type": "boolean"})
RULES = (WORLD / "night-rules.md").read_text("utf-8")
BOOKS = {number: file.read_text("utf-8") for number, file in enumerate(sorted((WORLD / "books").glob("*.yaml")), 1)}
TOWN = (WORLD / "town-guide.yaml").read_text("utf-8")


async def answer(model: Model, hostaway: Hostaway, locks: Locks, conversation: int) -> dict[str, Any]:
    thread = await hostaway.conversation(conversation)
    messages = await hostaway.messages(conversation)
    listing, now = thread["listingMapId"], in_malaysia(messages[-1]["date"])
    home, _ = home_of(listing)
    booking = await hostaway.reservation(thread["reservationId"]) if thread["reservationId"] else None
    writes = _booking(booking) if booking else "Nobody knows this number. It isn't on any booking."
    lock = locks.get(listing)
    state = "no battery" if not lock.battery else "works, online" if lock.online else "offline"
    days = await hostaway.calendar(listing, NIGHT - timedelta(days=7), NIGHT + timedelta(days=9))
    others = {other["id"]: _booking(other) for one in days for other in one["reservations"]}
    question = [
        f"It is {now:%A, %d %B %Y, %H:%M}.",
        f"# The night rules\n\n{RULES}",
        f"# The home\n\nNumber {home}, {HOMES['homes'][home - 1]['name']}. The door lock: {state}.",
        f"# The house book\n\n{BOOKS[home]}",
        f"# The town guide\n\n{TOWN}",
        f"# All bookings of this home\n\n{yaml.safe_dump([*others.values()], allow_unicode=True, sort_keys=False)}",
        "# The person who writes\n\n"
        + (writes if isinstance(writes, str) else yaml.safe_dump(writes, allow_unicode=True, sort_keys=False)),
        "# The conversation\n\n" + "\n".join(f"{'Guest' if m['isIncoming'] else 'You'}: {m['body']}" for m in messages),
    ]
    return await model.fill("plain chatbot", prompt("plain-chatbot"), "\n\n".join(question), REPLY)


def _booking(booking: dict[str, Any]) -> dict[str, Any]:
    return {
        "guest": booking["guestName"],
        "arrives": f"{booking['arrivalDate']} {booking['checkInTime']}:00",
        "leaves": f"{booking['departureDate']} {booking['checkOutTime']}:00",
        "status": booking["status"],
        "still to pay": f"RM {booking['remainingBalance']}",
        "door code": booking["doorCode"],
    }
